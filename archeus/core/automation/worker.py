"""The automation worker (P14, p14-design-gate §5, §11, §16): an outbox
consumer (`consumers.deliver`, at-least-once, in seq order) that runs ONE
writer command — `automations.react` — per event an automation cares about,
and, before it, one `automations.fire_due` when a schedule's time has come
(P21 slice H, claim-and-advance).

An event nothing matches costs one read and no write. A matching event's
runs, missions and suspensions commit together, so a re-delivery (a crash
before the effect row, a second worker, a replay) finds its runs and writes
nothing.

A reaction that RAISES is a fault, not an outcome (every expected outcome —
stale, escalated, rate-limited, denied — is a recorded run). The event is held
(`consumers.Hold`: the cursor stays, nothing after it overtakes it) and retried
after RETRY_S, doubling; after MAX_ATTEMPTS it is quarantined: its effect row
says `quarantined: <error>`, the cursor moves on, and `GET /v1/automations`
lists it. Attempts are counted per process (D11): a failed attempt committed
nothing, so a restart's fresh budget can repeat nothing.
"""

import logging
import time

from ...infra.db.writer import WriterBusy, WriterClosed
from ...infra.eventlog import consumers, outbox
from ..application import automations as A
from ..domain import events as ev
from ..homes import scrub_shape
from ..redact import redact

log = logging.getLogger('archeus.core')

CONSUMER = 'automation'
MAX_ATTEMPTS = 3
RETRY_S = 1.0
REASON_MAX = 200


def _reason(x):
    """A fault's cause as one line of at most REASON_MAX characters: it reaches the
    API, Control and the TUI, so a message that spans lines or echoes a payload is cut."""
    return ' '.join(redact(scrub_shape('%s: %s' % (type(x).__name__, x))).split())[:REASON_MAX]


class Automations:
    def __init__(self, db, *, actor, clock=time.monotonic, retry_s=RETRY_S):
        self.db, self.actor, self.clock, self.retry_s = db, actor, clock, retry_s
        self.on_wake = None
        self.stopping = lambda: False
        #: event seq -> (attempts, not before): what is held, and until when
        self.retrying = {}
        #: schedule id -> (attempts, not before) for a claim that raised (P21 D9)
        self.schedules_held = {}
        #: schedule id -> why it is quarantined, for the API's `waiting` (lasts for the process)
        self.schedule_faults = {}

    def quarantined_schedules(self):
        return dict(self.schedule_faults)

    def pending(self):
        with self.db.read() as conn:
            n = outbox.head(conn) - consumers.cursor(conn, CONSUMER)
        if n and self.on_wake is not None:
            self.on_wake()
        return n

    def detail(self):
        """What the thread's status adds (§16): held events and quarantines."""
        with self.db.read() as conn:
            q = len(A.quarantined(conn))
        held = dict(self.retrying)      # copy first: the worker thread writes this map
        return {'retrying': {s: a for s, (a, _) in held.items()},
                'quarantined': q + len(self.schedule_faults)}

    def sweep(self):
        return []

    def pass_once(self):
        fired = self._fire_due()
        return {'changed': consumers.deliver(self.db, CONSUMER, self._handle) > 0 or fired}

    def _fire_due(self):
        """P21 D9: claim the schedules whose time has come. A pass runs on every
        commit and at least every poll interval, so a time fires that late at
        most (WORLD_POLL_S). Each schedule is its own command: a claim that raises
        is held and retried like an event, then quarantined for this process, and
        the other schedules still fire."""
        # fyq1512b: a refused stamp is never due, so re-arm it first (Q201 option A);
        # a quarantined schedule is left as it is, and the next pass re-checks the rest.
        # fyq1576: a re-arm that keeps failing is counted in schedules_held and
        # quarantined by _claim_failed, the same counter and quarantine as a claim
        with self.db.read() as conn:
            refused = [a.id for a in A.refused_schedules(conn) if a.id not in self.schedule_faults]
        for aid in refused:
            held = self.schedules_held.get(aid)
            if held and self.clock() < held[1]:
                continue
            try:
                self.db.writer.execute(A.rearm, {'actor': self.actor, 'automation_id': aid})
                self.schedules_held.pop(aid, None)
            except WriterClosed:
                raise
            except WriterBusy:
                continue                    # queue full: retried on the next pass
            except Exception as x:
                self._claim_failed(aid, x, 're-arm')
        with self.db.read() as conn:
            ids = [a.id for a in A.due(conn, ev.now_iso())]
        fired = False
        for aid in ids:
            held = self.schedules_held.get(aid)
            if held and self.clock() < held[1]:
                continue
            try:
                ran = self.db.writer.execute(A.fire_due, {'actor': self.actor,
                                                          'automation_id': aid})['runs']
                self.schedules_held.pop(aid, None)
                fired = fired or bool(ran)
            except WriterClosed:
                raise
            except WriterBusy:
                continue                    # queue full: retried on the next pass, no attempt charged
            except Exception as x:
                self._claim_failed(aid, x, 'claim')
        return fired

    def _claim_failed(self, aid, x, step):
        """One failed attempt on a schedule (`step`: 're-arm' or 'claim'): held with a
        doubling wait, and after MAX_ATTEMPTS quarantined for this process with the reason."""
        held = self.schedules_held.get(aid)
        attempts = (held[0] if held else 0) + 1
        if MAX_ATTEMPTS <= attempts:
            self.schedules_held[aid] = (attempts, float('inf'))
            self.schedule_faults[aid] = 'quarantined after %d failures: %s' % (
                attempts, _reason(x))
            log.exception('automation: schedule %s quarantined after %d %s attempts',
                          aid, attempts, step)      # called from an except block: keeps the traceback
        else:
            self.schedules_held[aid] = (attempts, self.clock()
                                        + self.retry_s * 2 ** (attempts - 1))
            log.warning('automation: schedule %s %s failed (attempt %d), held: %s',
                        aid, step, attempts, x)

    def _relevant(self, e):
        if A.settles(e):
            return True
        with self.db.read() as conn:
            if not A.enabled(conn):
                return False
            return bool(A.candidates(conn, e))

    def _handle(self, e):
        held = self.retrying.get(e.seq)
        if held and self.clock() < held[1]:
            raise consumers.Hold
        try:
            if not self._relevant(e):
                self.retrying.pop(e.seq, None)
                return ''
            out = self.db.writer.execute(A.react, {'actor': self.actor, 'seq': e.seq})
        except WriterClosed:
            raise                           # Core is stopping: not this event's fault
        except WriterBusy as x:
            log.info('automation: event %d deferred, writer busy: %s', e.seq, _reason(x))
            raise consumers.Hold            # the queue is full, not the reaction: no attempt charged
        except Exception as x:
            attempts = (held[0] if held else 0) + 1
            if attempts >= MAX_ATTEMPTS:
                self.retrying.pop(e.seq, None)
                log.exception('automation: event %d quarantined after %d attempts', e.seq,
                              attempts)
                return 'quarantined: %s' % _reason(x)
            self.retrying[e.seq] = (attempts, self.clock() + self.retry_s * 2 ** (attempts - 1))
            log.warning('automation: event %d failed (attempt %d), held: %s', e.seq, attempts, x)
            raise consumers.Hold
        self.retrying.pop(e.seq, None)
        return ' '.join(out['runs'] + ([out['settled']] if out['settled'] else []))
