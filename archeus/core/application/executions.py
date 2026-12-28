"""The execution orchestrator's writer commands (P11, p11-design-gate §20.3).

Every function here is ONE writer transaction. State moves go through
`lifecycle.fire` (an edge of the P1 table plus the six P11 adds, audited by its
`execution.state_changed` event) and a mission moves only through
`commands.Missions`. Nothing here touches a process, a file or the network:
the execution manager (core/execution/manager.py) does that between commands
and records what happened through them.

What these commands decide, and nothing else:
- whether the execution is still bound to what was authorised (`binding`,
  p11-design-gate §7) — plan in force and intact, task running under it, the
  dispatch decision still the latest covered one;
- which edge an observed end takes, whether the task is charged an attempt
  (D9), and the task's and mission's response (§8.3);
- a hook request's answer, through P9's `evaluate_action` (§10.4).

Policy is P9's, resources are P10's: this module imports neither the policy
engine nor the router, and asks `authorization` / `resources` through their
entry points (a boundary test holds it to that).
"""

import contextlib
import dataclasses
import hashlib
import hmac
import json
import logging
import os
import re
import shlex
import time
from datetime import datetime, timezone

from ...infra import folders
from ...infra.db import rows
from ..domain import entities, ids, instants, states
from ..domain.actions import Action
from ..domain.events import caused_by, new_event
from ..domain.values import Ref, finite_number
from ..execution.command_allowlist import Allowed
from ..execution.canonical import (COMMAND_FIELDS, _stored_command, needs_command_cap,
                                  plain_command)
from . import authorization, lifecycle, peer_hold
from .attention import DENIAL_PAUSE, ESTOPPED, STOPPED_BY_USER
from .commands import Missions, active_plan
from .public import PATH_KEYS, system_value
from .queries import _homes

log = logging.getLogger('archeus.core')

#: live states: a process may exist, or the execution may still get one
LIVE = ('INTENT', 'STARTING', 'RUNNING', 'AWAITING_APPROVAL', 'PAUSING', 'PAUSED',
        'STOPPING', 'LOST', 'HANDING_OFF')
#: ends the task does not own: they spend no attempt (D9)
UNCHARGED = ('user', 'estop', 'ceiling', 'limit', 'pause_timeout', 'cancel',
             'binding', 'disarmed', 'pressure', 'handoff_user', 'path_too_long', 'spawn',
             'policy_missing', 'resume_failed', 'no_handover')
#: refusals every later attempt would repeat: the mission waits for the user
#: instead of re-dispatching the task (T-078)
BLOCKING = ('path_too_long', 'no_handover')
#: O7's spawn breaker and start wait, as the owner answered T-110 Q2-Q5 (2026-10-21):
#: 3 failed starts of a harness within 10 min open it; 5 min after its last failure
#: one task may try; a task waits 15 s after a failed start, doubling up to 5 min
SPAWN_TRIP, SPAWN_WINDOW_S, SPAWN_COOLDOWN_S = 3, 600, 300
SPAWN_WAIT_S, SPAWN_WAIT_MAX_S = 15, 300
#: how an end is reported, by the state it is observed in (§8.1)
_EXIT = {'ok': 'exited_success', 'error': 'exited_error'}
_USAGE_KEYS = ('tokens_in', 'tokens_out', 'cache_read', 'cache_write', 'cost_usd')
#: fyq1592 (Q245, Q248): run text over this cap is refused at the end record; the cap is the
#: Core text cap itself, not a copy. SUMMARY_SHOWN is the display cut, kept for the summary field.
PEER_TEXT_CAP = entities.Message._MAX_LEN['text']
SUMMARY_SHOWN = 2000
EVENT_LINES, EVENT_BYTES, LINE_CAP = 20, 2048, 200


def token_hash(token):
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


def _now_iso():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z')


def _event(tx, type_, e, actor, payload, mission=None):
    m = mission or lifecycle.load(tx, entities.Mission, e.mission_id).entity
    return tx.append(new_event(type_, Ref('execution', e.id), actor, payload=payload,
                               workspace=m.workspace_id, project=m.project_id))


def _fire(tx, e_id, trigger, actor, reason, fields=None):
    row, _ev = lifecycle.fire(tx, entities.Execution, e_id, trigger, actor=actor,
                              reason=reason, fields=fields)
    return row.entity


@contextlib.contextmanager
def _after(tx, ended):
    """What the task and its mission do in reply to *ended* (`execution.ended`, or None
    when nothing ended) carries it (p21 D13 (b), owner 2026-10-21). Scoped, because one
    command (an e-stop, a mission stop) can end several executions."""
    before = tx.cause
    if ended is not None:
        tx.cause = caused_by(ended)
    try:
        yield
    finally:
        tx.cause = before


def charged_attempts(tx, task_id):
    """How many of a task's executions spent an attempt (D9)."""
    return sum(1 for r in tx.where(entities.Execution, task_id=task_id)
               if r.entity.charged is not False)


# ── O7: the spawn breaker and the start wait (T-106) ────────────────────────
# Derived from the recorded starts alone (owner, T-110 Q10), so a restart neither
# loses the breaker nor gives a harness its attempts back.

def _tripped(times):
    # an INTENT that waited (its mission paused) can fail after a later one did:
    # rowid order is not time order
    times = sorted(times)
    return any(b - a <= SPAWN_WINDOW_S for a, b in zip(times, times[SPAWN_TRIP - 1:]))


def spawn_streak(newest_first):
    """The failed starts after the last start among one harness's executions
    (*newest_first*, read only as far as that start), and whether one dispatched
    after the last of them has not started yet (the half-open breaker's trial)."""
    fails, trial = [], False
    for x in newest_first:
        if x.stop_reason == 'spawn':
            fails.append(x)
        elif x.started_at:
            break
        elif x.state == 'INTENT' and not fails:
            trial = True
    return fails, trial


def breaker_state(times, trial, now):
    """None (closed), or {'state': 'open' | 'half_open', 'until'}: open until
    the cooldown after the latest failure, then half-open for one trial; while
    the trial has not started, everything else still waits."""
    if not _tripped(times):
        return None
    until = max(times) + SPAWN_COOLDOWN_S          # the times are never after now (_newest)
    if now < until:
        return {'state': 'open', 'until': until}
    if trial:
        return {'state': 'open', 'until': now + SPAWN_WAIT_S}
    return {'state': 'half_open', 'until': None}


def _decided(x, created_at):
    """When a row's place in the streak was decided: a failed start's end, else the
    start, else (a trial not yet started) its creation. Both readers use it (T-106 r5)."""
    if x.stop_reason == 'spawn':
        return x.ended_at
    return x.started_at or created_at


def _placed(x, created_at, now):
    """(x, epoch): *x* placed in the streak by its `_decided` stamp. A failed start whose
    stamp `instants.instant` cannot read (out of window, not a time) is placed at *now*,
    the transaction's time, so it counts as just failed and does not fall out of the
    window by its creation (owner Q302, option A); the row reads back at *now* through
    `_epoch`. Any other row (a start, a trial INTENT) with an unreadable stamp is placed
    by its creation stamp (owner Q200, option A). One warning names the row either way.
    None when no stamp reads: the row is logged and not counted."""
    stamp = _decided(x, created_at)
    at = instants.instant(stamp)
    if at is not None:
        return x, at.timestamp()
    if x.stop_reason == 'spawn':
        log.warning('execution %s: stamp %r is not a time, placed at now %s',
                    x.id, stamp, _iso(now))
        return dataclasses.replace(x, ended_at=_iso(now)), now
    at = instants.instant(created_at)
    if at is None:
        log.warning('execution %s: no readable time (%r, created %r), not counted',
                    x.id, stamp, created_at)
        return None
    log.warning('execution %s: stamp %r is not a time, counted by its creation %r',
                x.id, stamp, created_at)
    return dataclasses.replace(x, started_at=created_at), at.timestamp()


# the newest rows read by the spawn breaker (per harness) and by the accounts check (all
# executions); Q259 and Q318 (fyq1586) set the window at 600
NEWEST_ROWS = 600


def _other_harness(body, harness_id):
    """True when a body that will not decode names another harness at its top level (T-2769
    F3b). A body that names no harness, or is not a JSON object, is not known to be another's:
    it is held for the harness the caller asks about."""
    try:
        top = json.loads(body).get('harness_id')
    except (ValueError, TypeError, AttributeError, RecursionError):
        return False
    return top is not None and top != harness_id


def _newest(conn, harness_id, now, unreadable=None):
    """The harness's counting executions (a failed start, a start, a trial INTENT)
    decided at or before *now*, newest first by when each was decided (a failed start's
    end, a start, a trial's creation). A row decided
    after *now* is a backward clock step's: it is not history yet, so it counts for
    nothing (T-106 r4; were it counted, the window it opens would run from the recorded
    time, not from now). A trial INTENT counts only while its mission is EXECUTING: one
    parked by a pause or a block would hold every other task back until that mission
    moves. Rowid is creation order, which an INTENT that waited does not keep, so it
    only breaks ties. The instants are compared as parsed, not as text: created_at has
    milliseconds and the others do not. SQLite 3.31 has no json_extract (test_db_schema
    pins the floor), so the body is read here. Owner sign-off, T-106 r8: "Accept
    read-all, cap 600". The cap is by creation, not by decided time, and it counts
    counting rows only (the SQL drops the others, so 600 newer binding refusals cannot
    hide a tripped breaker): the streak reads the harness's 600 newest counting rows by
    creation and orders them here by decided time. A row created before 600 newer ones
    is outside the cap even when it was decided after them
    (test_O7_the_cap_is_by_creation_order); a decided-time cap needs a column or
    json1."""
    # ponytail: decodes the newest 600 counting rows per call (the owner's ceiling,
    # T-106 r8); a decided_at column (or json1 once the floor allows it) bounds it by time
    found = []
    key = '"harness_id": ' + json.dumps(harness_id)       # the body's own encoding of the key
    # LIKE reads _ and % in the id as wildcards: claude_code would also match claudeXcode's rows
    like = key.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
    for rec in conn.execute(
            "SELECT * FROM executions WHERE body LIKE ? ESCAPE '\\' AND (state = 'INTENT'"
            " OR body LIKE '%\"stop_reason\": \"spawn\"%' OR body LIKE '%\"started_at\": \"%')"
            " AND NOT (state = 'INTENT' AND mission_id IN"
            " (SELECT id FROM missions WHERE state != 'EXECUTING'))"
            " ORDER BY rowid DESC LIMIT ?", ('%' + like + '%', NEWEST_ROWS)):
        try:
            x = rows.decode(entities.Execution, rec).entity
        except (ValueError, IndexError, KeyError, TypeError, AttributeError) as err:
            if _other_harness(rec['body'], harness_id):
                continue            # the LIKE matched a nested "harness_id": not this harness's row
            log.warning('execution %s will not decode, not counted by the breaker: %s',
                        rec['id'], err)
            if unreadable is not None:
                unreadable.append(rec['id'])
            continue
        if x.harness_id != harness_id or not (
                x.stop_reason == 'spawn' or x.started_at or x.state == 'INTENT'):
            continue
        placed = _placed(x, rec['created_at'], now)
        if placed is not None and placed[1] <= now:
            found.append((placed[1], placed[0]))
    found.sort(key=lambda p: p[0], reverse=True)          # stable: rowid order breaks ties
    for _, x in found:
        yield x


def spawn_breaker(conn, harness_id, now):
    """The harness's breaker with the latest failure's reason, or None. Fail closed
    (fyq1523): a candidate row of this harness that will not decode may be a failed start,
    so the harness is held open for one wait while such a row is among the newest."""
    unreadable = []
    fails, trial = spawn_streak(_newest(conn, harness_id, now, unreadable))
    if unreadable:
        return {'state': 'open', 'until': now + SPAWN_WAIT_S,
                'error': 'execution %s will not decode' % unreadable[0]}
    b = breaker_state([_epoch(x.ended_at) for x in fails], trial, now)
    return b and dict(b, error=max(fails, key=lambda x: _epoch(x.ended_at)).summary)


def spawn_wait_s(n):
    return min(SPAWN_WAIT_S * 2 ** (n - 1), SPAWN_WAIT_MAX_S)


def spawn_wait(conn, task_id, now):
    """Until when (epoch) the task waits after its failed starts in a row, or None."""
    # a row decided after now is a backward clock step's, not history yet (as _newest)
    unreadable = []
    decided = [_placed(r.entity, r.created_at, now)
               for r in rows.listed(conn, entities.Execution, task_id=task_id,
                                    unreadable=unreadable)]
    if unreadable:                  # fail closed (fyq1523): the task waits while the row stays bad
        return now + SPAWN_WAIT_S
    xs = [x for x, at in sorted((p for p in decided if p is not None), key=lambda p: p[1])
          if at <= now]
    n = next((i for i, x in enumerate(reversed(xs)) if x.stop_reason != 'spawn'), len(xs))
    if not n:
        return None
    until = _epoch(xs[-1].ended_at) + spawn_wait_s(n)
    return until if now < until else None


def _spawn_failed(tx, actor, e, reason):
    """The breaker opening on this failure is said once (P21 D1: the tray says
    it); a failed half-open trial only keeps it open."""
    # the failure's own stamp, not tx.now: refuse stamps whole seconds inside the
    # command, so a second boundary between the two would drop this very failure.
    # A stamp the clock wrote out of window cannot be read: the clock now bounds the
    # streak instead (tx.now, not the wall clock), and the failure is placed at tx.now (_placed)
    own = instants.instant(e.ended_at)
    if own is None:
        own = instants.instant(tx.now)
    fails, _ = spawn_streak(_newest(tx.conn, e.harness_id, own.timestamp()))
    times = [_epoch(x.ended_at) for x in fails]
    if _tripped(times) and not _tripped([t for x, t in zip(fails, times) if x.id != e.id]):
        tx.append(new_event('harness.state_changed', Ref('harness', e.harness_id), actor,
                            payload={'breaker': 'open', 'reason': reason},
                            workspace=ids.GLOBAL_WORKSPACE))


# ── the binding (§7) ────────────────────────────────────────────────────────

def binding(conn, e):
    """Why *e* is no longer bound to what was authorised, or None when it is."""
    prow = active_plan(conn, e.mission_id)
    if prow is None or prow.entity.id != e.plan_id or prow.entity.state != 'APPROVED':
        return 'the plan it was dispatched under is no longer in force'
    plan = prow.entity
    if plan.digest != e.plan_digest or not authorization.intact(conn, plan):
        return 'plan v%d does not match its recorded digest' % plan.plan_version
    trow = rows.get(conn, entities.Task, e.task_id)
    if trow is None or trow.entity.plan_id != plan.id or trow.entity.state != 'RUNNING':
        return 'task is not running under this plan'
    latest = [r.entity for r in rows.where(conn, entities.PolicyDecision,
                                                     task_id=e.task_id)
              if r.entity.stage == 'dispatch']
    if not latest or latest[-1].id != e.policy_decision_id or latest[-1].outcome != 'covered':
        return 'its dispatch authorisation was superseded'
    return None


# ── process start and progress ──────────────────────────────────────────────

def prepare_process(tx, *, actor, execution_id, token_digest, workdir, branch, process_seq,
                    isolated, inventory_sha256=None, inventory_size=None, seed_revision=None,
                    broker_digest=None, head=None, can_resume=False, handover=None,
                    inventory_cut=False):
    """Before a process starts: the binding still holds (else the execution ends
    uncharged and the task is re-dispatched), and the new process's number,
    workdir, branch and hook token hash are recorded — and (P20, ADR-0049) the
    inventory of what its settings sources load, an artifact the manager has
    already stored, referenced from the execution. The isolation decision
    (T-035) is recorded at the first preparation; a later one under a different
    decision ends the execution uncharged, and a legacy row stays unknown. So is
    the commit its seed was built from (K2, T-049 §7): a resume must name the one
    recorded, None included, or it ends uncharged the same way. A process that
    reaches its model through the PV-20 broker records its grant's token digest,
    a fresh one per process; every other records None."""
    if not isinstance(isolated, bool):
        raise ValueError('prepare_process needs the isolation decision as a bool')
    if seed_revision is not None and not (isinstance(seed_revision, str)
                                          and entities.SEED_REVISION.fullmatch(seed_revision)):
        raise ValueError('a seed revision is a commit id: %r' % (seed_revision,))
    e = lifecycle.load(tx, entities.Execution, execution_id).entity
    if e.state not in ('INTENT', 'PAUSED', 'AWAITING_APPROVAL'):
        raise lifecycle.IllegalTrigger('execution', e.state, 'prepare_process',
                                       'no process may be started in this state')
    if process_seq != e.process_seq + 1:
        raise ValueError('process %d of %s cannot follow %d' % (process_seq, e.id,
                                                                e.process_seq))
    # a refusal, not IllegalTrigger: the manager's pass treats that as a lost
    # race and would re-attempt (and re-refuse) a PAUSED execution forever
    if e.process_seq >= 1 and e.isolated is not None and e.isolated != isolated:
        why = 'its isolation decision changed (recorded %s, now %s)' % (e.isolated, isolated)
        return dict(refuse(tx, actor=actor, execution_id=e.id, reason=why,
                           stop_reason='binding'), refused=why)
    if e.process_seq >= 1 and seed_revision != e.seed_revision:
        why = 'its seed changed (recorded %s, now %s)' % (e.seed_revision, seed_revision)
        return dict(refuse(tx, actor=actor, execution_id=e.id, reason=why,
                           stop_reason='binding'), refused=why)
    recorded = isolated if e.process_seq == 0 else e.isolated
    seed = seed_revision if e.process_seq == 0 else e.seed_revision
    why = binding(tx.conn, e)
    if why is None and e.process_seq == 0 and takes_handover(tx, e) != handover:
        why = 'the session this mission starts from was changed while it was being prepared'
    if why is not None:
        return dict(refuse(tx, actor=actor, execution_id=e.id, reason=why,
                           stop_reason='binding'), refused=why)
    if inventory_sha256 is not None and tx.get(entities.Artifact, inventory_sha256) is None:
        tx.insert(entities.Artifact(id=inventory_sha256, media_type='application/json',
                                    size=inventory_size), actor=actor)
    choice = ref = None
    if e.process_seq == 0:
        from ..execution import session_choice
        facts = session_facts(tx, e, workdir=workdir, isolated=isolated,
                              inventory_sha256=None if inventory_cut else inventory_sha256,
                              can_resume=can_resume, handover=handover)
        kept, condition = session_choice.decide(facts)
        ref = facts['session'] if kept else None
        choice = {'kept': kept, 'condition': condition, 'from': facts['from']}
        got = {'session_choice': choice}
        if ref:
            # named now, so nothing deletes the conversation while this attempt runs in
            # it; marked, so it is not read as a session the process reported
            got['adapter_state'] = {'session': ref, 'kept': True}
        tx.update(entities.Execution, e.id, got, actor=actor)
    tx.update(entities.Execution, e.id, {'process_seq': process_seq, 'workdir': workdir,
                                         'branch': branch, 'hook_token_hash': token_digest,
                                         'broker_token_hash': broker_digest,
                                         'hook_seq': 0 if e.process_seq == 0 else e.hook_seq,
                                         'isolated': recorded, 'seed_revision': seed,
                                         'inventory_sha256': inventory_sha256},
              actor=actor)
    _event(tx, 'execution.prepared', e, actor, {'process_seq': process_seq, 'workdir': workdir,
                                                'branch': branch,
                                                'inventory': inventory_sha256,
                                                'isolated': recorded,
                                                'seed_revision': seed,
                                                'session': choice,
                                                # where an in-place task's change starts (Q429)
                                                'head': head})
    return {'execution_id': e.id, 'process_seq': process_seq, 'refused': None,
            'resume_ref': ref}


def previous_attempt(tx, e):
    """The attempt of *e*'s task just before it, or None."""
    got = [r.entity for r in tx.where(entities.Execution, task_id=e.task_id)
           if r.entity.attempt < e.attempt]
    return max(got, key=lambda x: x.attempt) if got else None


def home_of(tx, e):
    """The account home *e* runs on: its account's, else the one its route decision
    recorded for the harness's own account (ADR-0048 D-25.2)."""
    if e.account_id is not None:
        return tx.get(entities.Account, e.account_id).entity.home_ref
    row = e.route_decision_id and tx.get(entities.RouteDecision, e.route_decision_id)
    if not row:
        return None
    return next((a.get('home_ref') for a in
                 (row.entity.input_snapshot or {}).get('accounts') or ()
                 if a.get('id') is None and a['harness'] == e.harness_id
                 and a.get('ref') == row.entity.account_ref), None)


def takes_handover(tx, e):
    """The session whose hand-over *e*'s prompt carries, or None (ADR-0055 clause 2):
    the mission starts from one, the task depends on no other, and it has not had
    its first run."""
    prefs = lifecycle.load(tx, entities.Mission, e.mission_id).entity.resource_preferences or {}
    if prefs.get('session_policy') != 'from_session':
        return None
    if lifecycle.load(tx, entities.Task, e.task_id).entity.depends_on or _ran(
            r.entity for r in tx.where(entities.Execution, task_id=e.task_id)
            if r.entity.attempt < e.attempt):
        return None
    return prefs['from_session']


def _ran(attempts):
    """Whether one of *attempts* is the task's first run: charged and started, or
    prepared and not ended. One that never started told nobody anything."""
    return any(a.process_seq and (a.charged is None or a.charged and a.started_at)
               for a in attempts)


def can_still_hand_over(tx, mission_id):
    """Whether a session chosen now would reach a task of *mission_id*."""
    first = [r.entity for r in tx.where(entities.Task, mission_id=mission_id)
             if not r.entity.depends_on]
    return not first or any(
        t.state not in states.terminal('task')
        and not _ran(r.entity for r in tx.where(entities.Execution, task_id=t.id))
        for t in first)


def session_facts(tx, e, *, workdir, isolated, inventory_sha256, can_resume, handover=None):
    """What `session_choice.decide` judges for the first process of *e*, plus `from`,
    the attempt whose session it is."""
    from ..execution import session_choice
    m = lifecycle.load(tx, entities.Mission, e.mission_id).entity
    t = lifecycle.load(tx, entities.Task, e.task_id).entity
    p = previous_attempt(tx, e)
    failed = {r.entity.execution_id
              for r in tx.where(entities.Verification, plan_id=t.plan_id)
              if r.entity.subject == Ref('task', t.id) and r.entity.state == 'FAILED'}
    ref = p and _reported_session(p)
    ended, now = instants.instant(p and p.ended_at), instants.instant(tx.now)
    named = [s for s in (r.entity for r in tx.where(entities.Session))
             if ref and (s.provider_session_ref or '').casefold() == ref.casefold()]
    # a record a person holds of this conversation, or an attempt that already took it
    held = bool(ref) and (any(s.mode != 'headless' for s in named) or any(
        (x.entity.session_choice or {}).get('kept')
        and x.entity.session_choice['from'] == p.id and x.entity.id != e.id
        for x in tx.where(entities.Execution, task_id=e.task_id)))
    old = p or e
    return {
        'from': p.id if p else None,
        'handover': handover,
        'policy': (m.resource_preferences or {}).get('session_policy') or 'auto',
        'verifier': t.kind == 'verification', 'handed_off': e.handoff_from is not None,
        'previous': p is not None,
        'resume_failed': old.stop_reason == 'resume_failed',
        'ended_ok': old.state == 'ENDED_OK',
        'failed_attempts': len(failed), 'previous_failed': old.id in failed,
        'isolated': isolated, 'previous_isolated': old.isolated,
        'harness': (old.harness_id, e.harness_id),
        'account': (old.account_id, e.account_id),
        'home': (home_of(tx, old), home_of(tx, e)),
        'model': (old.model, e.model),
        # REQUESTED says only what was asked for; a harness that answers is observed
        'served_known': old.served_level in ('SERVED', 'BILLED'),
        'served_other': session_choice.served_other(old.model, old.served_model),
        'deleted': any(s.deleted_at or s.deleting_at for s in named),
        'effort': (old.effort, e.effort),
        # no execution is given a permission mode of its own: what it may do is what
        # its settings sources load, which the inventory records; one cut short is None,
        # since two cut lists can be equal and stand for different settings
        'permission': (old.inventory_sha256, inventory_sha256),
        'folder': (old.workdir, workdir), 'pressure': old.pressure,
        'age_s': (now - ended).total_seconds() if ended and now else None,
        'can_resume': can_resume, 'session': ref, 'held': held}


def _reported_session(e):
    """The provider session *e*'s own process named, or None."""
    state = e.adapter_state or {}
    ref = None if state.get('kept') else state.get('session')
    return ref if isinstance(ref, str) and ref else None


def _no_work(e, usage):
    """A kept process that ran no tool and consumed nothing: its resume failed, not the
    task (ADR-0055 clause 6). After any work its error is the attempt's own."""
    return bool((e.session_choice or {}).get('kept') and e.process_seq == 1
                and not e.hook_seq and not e.pressure
                and not any(v > 0 for got in (_usage(usage), e.usage or {})
                            for v in got.values()))


class SeedRefused(Exception):
    """No base an execution's seed may be built from: it is refused, charged, and on
    its task's last attempt the task fails with `failure_class`."""

    def __init__(self, why, failure_class):
        super().__init__(why)
        self.failure_class = failure_class


def seed_base(conn, e):
    """T-049 §2: the commit *e*'s seed is built from, read from Core's write-once
    records only (a retry: the latest earlier attempt's), or None for a first
    attempt, whose base the node reads once from the user's repository. A hand-off
    continuation continues its predecessor's import (K3); without one there is
    nothing to continue, and under T-030 §3.3 Q2 (owner, A) that is a charged
    failure of class `import`, never a seed of something else. A retry takes the
    latest earlier seeded attempt's import, else that attempt's own seed."""
    if e.handoff_from is not None:
        prev = rows.get(conn, entities.Execution, e.handoff_from).entity
        if prev.import_revision is None:
            raise SeedRefused('%s continues %s, which has no import' % (e.id, prev.id),
                              'import')
        return prev.import_revision
    earlier = [r.entity for r in rows.where(conn, entities.Execution, task_id=e.task_id)
               if r.entity.attempt < e.attempt and r.entity.seed_revision is not None]
    if not earlier:
        return None
    last = max(earlier, key=lambda x: x.attempt)
    return last.import_revision or last.seed_revision


def refuse(tx, *, actor, execution_id, reason, stop_reason, facts=None,
           failure_class='execution', missions=None):
    """An execution with no process ends here: INTENT never spawned
    (ABANDONED), a paused or waiting one is discarded (ENDED_KILLED). Uncharged,
    and the task goes back to READY, unless the reason is the task's own (a
    workspace that cannot be made, §28 note 11): that one spends an attempt. A
    BLOCKING reason also blocks the mission on *reason* (needs *missions*), so
    the READY task is not dispatched again until the user resumes it."""
    from . import queries
    e = lifecycle.load(tx, entities.Execution, execution_id).entity
    fields = {'stop_reason': stop_reason, 'charged': stop_reason not in UNCHARGED,
              'ended_at': _now_iso(),
              'hook_token_hash': None, 'broker_token_hash': None}
    if stop_reason == 'spawn':
        fields['summary'] = reason          # what the harness's status shows (T-106)
    ended = None
    if e.state == 'INTENT':
        e = _fire(tx, e.id, 'spawn_failed', actor, reason,
                  dict(fields, exit_reason='abandoned'))
    else:
        e = _fire(tx, e.id, 'discarded', actor, reason, dict(fields, exit_reason='killed'))
        _ledger(tx, actor, e, None)
        # the session is Core's record of what ran, whoever ends the execution: a user's
        # stop or e-stop of a halted one ends it from their own command (T-101). Only
        # here: every other end is Core recording what it observed, and keeps its guard
        e = _finish(tx, actor, e, facts, session_actor=(
            actor if actor.kind == 'system'
            else Ref('system', queries.system_principal(tx.conn))))
        ended = _event(tx, 'execution.ended', e, actor, _end_payload(e))
    with _after(tx, ended):
        out = _respond(tx, actor, e, reason, failure_class)
        if stop_reason in BLOCKING:
            _block(tx, actor, missions, e.mission_id, reason)
        if stop_reason == 'spawn':
            _spawn_failed(tx, actor, e, reason)
    return out


def record_process(tx, *, actor, execution_id, pid, create_time, process_seq, context_cut=None):
    """The process exists: INTENT -> STARTING (`spawn`), PAUSED -> STARTING
    (`resume`) or AWAITING_APPROVAL -> STARTING (`resume_approved`). *context_cut* is
    what the memory trim kept and dropped for this process (Q270), or None."""
    e = lifecycle.load(tx, entities.Execution, execution_id).entity
    if process_seq != e.process_seq:
        raise ValueError('process %d was not prepared for %s' % (process_seq, e.id))
    trigger = {'INTENT': 'spawn', 'PAUSED': 'resume',
               'AWAITING_APPROVAL': 'resume_approved'}.get(e.state)
    if trigger is None:
        raise lifecycle.IllegalTrigger('execution', e.state, 'record_process',
                                       'a process can only start from INTENT or a halt')
    if trigger == 'resume_approved':
        # the manager read the approval in an earlier transaction; it may be decided since
        if not _granted(_approval(tx.conn, e), tx.now):
            raise lifecycle.IllegalTrigger('execution', e.state, 'record_process',
                                           'its approval is no longer granted')
    e = _fire(tx, e.id, trigger, actor, 'process %d started (pid %d)' % (process_seq, pid),
              {'pid': pid, 'create_time': create_time,
               'started_at': e.started_at or _now_iso()})
    ev = _event(tx, 'execution.started', e, actor, {
        'pid': pid, 'create_time': create_time, 'process_seq': process_seq,
        'task_id': e.task_id, 'attempt': e.attempt, 'harness_id': e.harness_id,
        'account_id': e.account_id, 'model': e.model, 'context_cut': context_cut})
    return {'execution_id': e.id, 'state': e.state, 'seq': ev.seq}


def record_progress(tx, *, actor, execution_id, offset, events=0, lines=(), usage=None,
                    pressure=None, context=None, served=None):
    """New stream output was read up to *offset*: the offset (never backwards),
    the cumulative usage, the pressure with its basis (ADR-0047 §2), the served
    model at its provenance level (ADR-0031 §6), `first_output`, and
    `execution.progress`."""
    e = lifecycle.load(tx, entities.Execution, execution_id).entity
    if e.state not in LIVE:
        raise lifecycle.IllegalTrigger('execution', e.state, 'record_progress',
                                       'the execution has already ended')
    if offset < e.stream_offset:
        raise ValueError('progress for %s went backwards (%d < %d)'
                         % (e.id, offset, e.stream_offset))
    if e.state == 'STARTING' and events:
        e = _fire(tx, e.id, 'first_output', actor, 'the process wrote output')
    got = {'stream_offset': offset}
    if _usage(usage):          # a report with no usable figure keeps the stored usage
        got['usage'] = _usage(usage)
    if pressure is not None:
        if not finite_number(pressure):
            raise ValueError('pressure is a finite number, got %r' % (pressure,))
        got['pressure'] = round(float(pressure), 4)
    if context is not None:
        got['context'] = dict(context)
    got.update(_served(e, served))
    if 'served_level' not in got and offset == e.stream_offset \
            and got.get('usage', e.usage) == e.usage \
            and got.get('pressure', e.pressure) == e.pressure \
            and got.get('context', e.context) == e.context:
        return {'execution_id': e.id, 'offset': offset}          # nothing new
    tx.update(entities.Execution, e.id, got, actor=actor)
    from ..homes import cut_safe
    from . import resources
    last, size, homes = [], 0, None
    for line in reversed(list(lines)[-EVENT_LINES:]):        # the newest lines win the cap
        if len(line) > LINE_CAP:
            homes = homes or resources.bound_homes(tx.conn, tx.live)
            line = cut_safe(line, homes, LINE_CAP)
        if size + len(line) > EVENT_BYTES:
            break
        last.append(line)
        size += len(line)
    last.reverse()
    _event(tx, 'execution.progress', e, actor, {'offset': offset, 'events': events,
                                                'last': last, 'usage': got.get('usage')})
    return {'execution_id': e.id, 'offset': offset}


def _served(e, served):
    """The provenance fields to write for a reported {level, model} (ADR-0031 §6):
    a level is never lowered; at the same level a later report of another model
    wins (the harness changed model mid-run). SERVED and BILLED name the exact
    revision; REQUESTED and ROUTED never claim one."""
    levels = entities.PROVENANCE_LEVELS
    if (not served or not isinstance(served.get('model'), str) or not served['model']
            or served.get('level') not in levels):
        return {}
    level, model = served['level'], served['model'][:200]
    old = levels.index(e.served_level) if e.served_level else -1
    if levels.index(level) < old or (levels.index(level) == old and model == e.served_model):
        return {}
    out = {'served_level': level, 'served_model': model}
    if level in ('SERVED', 'BILLED'):
        out['model_revision'] = model
    return out


def _usage(usage):
    """The adapter's usage in the ledger's vocabulary (provider figures only)."""
    alias = {'input_tokens': 'tokens_in', 'output_tokens': 'tokens_out',
             'cache_read_input_tokens': 'cache_read',
             'cache_creation_input_tokens': 'cache_write', 'total_cost_usd': 'cost_usd'}
    out = {}
    for k, v in (usage or {}).items():
        k = alias.get(k, k)
        if k not in _USAGE_KEYS or isinstance(v, bool):
            continue
        if k == 'cost_usd':
            if finite_number(v) and v >= 0:
                out[k] = v
        elif isinstance(v, int) and v >= 0:
            out[k] = v
    return out


# ── ends (§8.1, §8.3) ───────────────────────────────────────────────────────

def _end_payload(e, facts=None):
    out = {'exit_reason': e.exit_reason, 'exit_code': e.exit_code, 'task_id': e.task_id,
           'attempt': e.attempt, 'stop_reason': e.stop_reason, 'charged': e.charged,
           'final_offset': e.stream_offset, 'import_revision': e.import_revision}
    if (facts or {}).get('import_counts'):
        # what the import left out of its commit (T-051 §3): deleted seed paths and
        # dropped empty directories, recorded with the end that imported
        out['import_counts'] = dict(facts['import_counts'])
    if 'origin' in (facts or {}):
        # advisory (core/execution/origin.py): where the imported files came from
        out['origin'] = facts['origin']
        out['automation_touched'] = facts['automation_touched']
    return out


def imports(state, exit_code, killed, halted, output):
    """The route on which a seeded execution's end imports its workspace (K3,
    C-1012-T030-2 §2): a clean exit of a running execution, or of a starting one
    that wrote output. One classification for the manager, which captures it
    before the import, and for `record_end`, which checks it still holds."""
    return (exit_code == 0 and not killed and not halted
            and (state == 'RUNNING' or state == 'STARTING' and output))


def hold_text(tx, *, actor, execution_id, text, now=None):
    """Hold owner text for a running execution (fyq1592 Q246, NQ-4). False when refused; when
    the hold was full, the oldest text is dropped and execution.peer_text_dropped is written."""
    dropped = peer_hold.hold(execution_id, text, now)
    if dropped is None:
        return False
    if dropped:
        e = lifecycle.load(tx, entities.Execution, execution_id).entity
        for _ in range(dropped):
            _event(tx, 'execution.peer_text_dropped', e, actor,
                   {'limit': peer_hold.HOLD_MAX, 'dropped': 1})
    return True


def waive_handback(tx, *, actor, execution_id, reason):
    """The coordinator's waiver of an incomplete hand-back (Q321, MR-4): the accept of the
    mission is allowed past it. A waiver needs a reason, which is recorded on the execution
    and as an event."""
    if not isinstance(reason, str) or not reason.strip():
        raise ValueError('a hand-back waiver needs a reason')
    e = lifecycle.load(tx, entities.Execution, execution_id).entity
    if e.report_status is None:
        raise ValueError('execution %s has no incomplete hand-back to waive' % e.id)
    tx.update(entities.Execution, e.id, {'handback_waiver': reason.strip()}, actor=actor)
    _event(tx, 'execution.handback_waived', e, actor,
           {'reason': reason.strip(), 'report_status': e.report_status})
    return {'execution_id': e.id, 'report_status': e.report_status}


#: the labelled fields a hand-back must carry (SQQ-2, pv39 note; owner Q277, Q321)
HANDBACK_LABELS = ('Goal:', 'Decisions taken:', 'Next steps:')


def handback_check(text):
    """(report_status, missing labels) of an ok end's hand-back. No text at all is
    `report_missing`; text without every labelled line is `report_invalid`; a complete
    hand-back is (None, []). The mission accept is refused while it stands, until a waiver
    with a reason is recorded (owner Q321, which overrides Q277's flag-only)."""
    if not (text or '').strip():
        return 'report_missing', list(HANDBACK_LABELS)
    missing = [lab for lab in HANDBACK_LABELS
               if not re.search(r'^\s*(?:[-*]\s*)?' + re.escape(lab), text, re.M)]
    return ('report_invalid', missing) if missing else (None, [])


def record_end(tx, *, actor, execution_id, exit_code, killed=False, halted=False, failure=None,
               usage=None, summary='', adapter_state=None, final_offset=None, output=True,
               facts=None, usage_total=False, isolated=False, core_halt=False,
               import_revision=None, no_import=None, start_failed=False):
    """A process of *execution_id* is gone. Which edge that is depends on the
    state it was observed in; a second report of the same end is an invalid
    transition (nothing changes). A vanished process is never success: without
    an observed exit code 0 there is no ENDED_OK.

    For an *isolated* execution a PAUSING or HANDING_OFF end is decided by Core's
    own state and observed exit, never by the execution's halt report (PV-20 §3.3
    H2, A7): an exit 0 pauses (a hand-off goes through `record_handoff`), anything
    else is ENDED_ERROR. *core_halt* is Core's own halt decision, never a report.

    A seeded execution's ENDED_OK is written with its *import_revision* in the same
    transaction (K3, T-051 §5); without one the end stands and the task takes the
    charged failure of class `import` (§7, owner A), *no_import* saying why.

    *start_failed*: the exit was the relay's own, the CLI never ran. The end is a failed
    start (`spawn`): uncharged, waited for and counted by the harness's breaker."""
    e = lifecycle.load(tx, entities.Execution, execution_id).entity
    if len(summary or '') > PEER_TEXT_CAP and e.state in ('RUNNING', 'PAUSING', 'HANDING_OFF'):
        # fyq1592 (Q245, NQ-2): over-cap run text is refused, never stored. The run keeps its
        # real end state; the text is dropped, so its hand-back is missing (report_missing).
        _event(tx, 'execution.peer_text_refused', e, actor,
               {'length': len(summary), 'cap': PEER_TEXT_CAP})
        summary = ''
    _import_once(e, import_revision)
    clean = exit_code == 0 and not killed
    if import_revision is not None or no_import is not None:
        # an import was attempted on the route the manager captured: either outcome
        # stands only if that route still holds (C-1012-T030-2 §2 step 5)
        if not (clean and not halted):
            raise ValueError('only a clean end imports its workspace')
        if not imports(e.state, exit_code, killed, halted, output):
            # the row moved after the route was captured: a lost race, and the
            # import, kept in the store, is never recorded
            raise lifecycle.IllegalTrigger('execution', e.state, 'record_end',
                                           'an import is recorded only by a running end')
    if isolated and e.state == 'HANDING_OFF' and clean:
        raise lifecycle.IllegalTrigger('execution', e.state, 'record_end',
                                       'an isolated hand-off that exited 0 ends through '
                                       'record_handoff')
    # T-025 C1: an isolated end during a hand-off Core asked for is not the execution
    # failing, so it spends no attempt; A7 still makes the end ENDED_ERROR
    core_handoff = isolated and e.state == 'HANDING_OFF' and e.stop_reason in UNCHARGED
    if final_offset is not None and final_offset > e.stream_offset:
        tx.update(entities.Execution, e.id, {'stream_offset': final_offset}, actor=actor)
    fields = {'adapter_state': dict(adapter_state) if adapter_state else e.adapter_state,
              'failure': failure, 'summary': (summary or e.summary)[:SUMMARY_SHOWN]}
    end = {'end_state_digest': (facts or {}).get('end_state')}
    got = _usage(usage)
    reported = {'usage': got} if got else {}
    if e.state == 'AWAITING_APPROVAL':
        # the hook halted it for an approval: the execution waits, the process is gone
        tx.update(entities.Execution, e.id, dict(reported, adapter_state=fields['adapter_state'],
                                                 pid=None, create_time=None,
                                                 hook_token_hash=None,
                                                 broker_token_hash=None), actor=actor)
        _ledger(tx, actor, e, usage, usage_total)
        _event(tx, 'execution.halted', e, actor, {'exit_code': exit_code,
                                                  'process_seq': e.process_seq})
        return {'execution_id': e.id, 'state': e.state, 'waiting': True}
    if e.state == 'PAUSING' and (core_halt or (clean if isolated else halted)):
        e = _fire(tx, e.id, 'halted_at_boundary', actor, 'halted at a tool boundary',
                  dict(fields, pid=None, create_time=None, hook_token_hash=None,
                       broker_token_hash=None, **reported))
        _ledger(tx, actor, e, usage, usage_total)
        return {'execution_id': e.id, 'state': e.state}
    if e.state == 'STOPPING':
        e = _fire(tx, e.id, 'process_gone', actor, 'the process is gone',
                  dict(fields, exit_reason='killed', exit_code=exit_code,
                       charged=e.stop_reason not in UNCHARGED, ended_at=_now_iso(),
                       hook_token_hash=None, broker_token_hash=None, **end))
        return _ended(tx, actor, e, usage, facts, usage_total)
    # whatever the adapter calls the error (Claude says 'resource' of a resume it refuses);
    # a limit and a sign-in failure are the account's, and stay what they are
    dead = (not start_failed and not killed and not halted
            and failure not in ('limit', 'auth')
            and exit_code != 0 and _no_work(e, usage))
    if e.state == 'STARTING':
        if not output and not start_failed:
            return lost(tx, actor=actor, execution_id=e.id,
                        reason='the process exited without output', resume_failed=dead)
        e = _fire(tx, e.id, 'first_output', actor, 'the process wrote output')
    if e.state not in ('RUNNING', 'PAUSING', 'HANDING_OFF'):
        raise lifecycle.IllegalTrigger('execution', e.state, 'record_end',
                                       'the execution has already ended')
    ok = exit_code == 0 and not killed and not halted
    missing = _missing_import(e, import_revision, no_import) if ok else None
    # SQQ-2 (Q277): an ok end whose hand-back is incomplete is flagged, never blocked
    # Q322: the check reads the full text record_end received, before the display cut
    report, lacking = handback_check(summary) if ok else (None, [])
    # a resource's failure spends no attempt only where the breaker can see it: a
    # registered account (§12.4); on a harness's own account it is charged, so it
    # cannot retry forever. A halt Core did not ask for (the hook failed closed) is
    # charged for the same reason.
    dead = dead and e.state == 'RUNNING'
    uncharged = dead or core_handoff or (failure in ('resource', 'auth')
                                         and e.account_id is not None)
    stop = ('limit' if failure == 'limit' and e.account_id is not None
            else 'resume_failed' if dead else None)
    if dead:
        # the stop reason says it; the harness's word for it is no error of the account,
        # so its breaker must not read one
        fields['failure'] = None
    if start_failed:
        stop = 'spawn'
        fields['summary'] = 'the relay could not start the program (exit %s)' % exit_code
    e = _fire(tx, e.id, _EXIT['ok' if ok else 'error'], actor,
              'exit code %s%s' % (exit_code, ' (halted without being asked)' if halted else ''),
              dict(fields, exit_reason='ok' if ok else 'error', exit_code=exit_code,
                   charged=missing is not None or not (uncharged or stop),
                   stop_reason=stop or e.stop_reason, ended_at=_now_iso(),
                   hook_token_hash=None, broker_token_hash=None,
                   import_revision=import_revision, report_status=report, **end))
    if report:
        _event(tx, 'execution.handback_incomplete', e, actor,
               {'report_status': report, 'missing': lacking})
    out = _ended(tx, actor, e, usage, facts, usage_total, missing)
    if start_failed:
        _spawn_failed(tx, actor, lifecycle.load(tx, entities.Execution, e.id).entity,
                      fields['summary'])
    return out


def _finish(tx, actor, e, facts, session_actor=None):
    """What every end of an execution that ran leaves behind (p12-design-gate
    §6, D5): the headless session it ran in, and its checkpoint."""
    from ..execution import checkpoint
    from . import sessions
    if e.process_seq >= 1 and e.session_id is None:
        sessions.headless_session(tx, actor=session_actor or actor, execution=e,
                                  provider_session_ref=_reported_session(e))
        e = lifecycle.load(tx, entities.Execution, e.id).entity
    if checkpoint.ran(e):
        checkpoint.derive(tx, actor=actor, execution=e, facts=facts)
    return e


def _ledger(tx, actor, e, usage, total=False):
    """Attributable truth (P10): one row per execution that ran, against where
    it was routed — also when it reported nothing (`basis: none`), so no
    consumption hides behind a missing row (ADR-0048 D-25.3). `total` is the
    adapter saying the figures are the harness's own total for the process; a
    second process (a resume) or the last progress report is a lower bound."""
    if e.route_decision_id is None or e.process_seq < 1:
        return                      # never spawned: nothing was consumed
    u = _usage(usage)
    held = tx.where(entities.UsageLedger, execution_id=e.id)
    if not u:
        # the halt or approval that kept it alive already wrote its row from these figures
        u, total = _usage(e.usage), False
        if held and (not u or held[0].entity.basis != 'none'):
            return
    # ponytail: one row per execution, so a resumed one is only a lower bound;
    # per-process rows would make it a total
    basis = 'none' if not u else 'reported_total' if total and e.process_seq == 1 else 'partial'
    if held:
        tx.update(entities.UsageLedger, held[0].entity.id, dict(u, basis=basis), actor=actor)
        return
    tx.insert(entities.UsageLedger(id=ids.new_id('usage_ledger'), execution_id=e.id,
                                   route_decision_id=e.route_decision_id,
                                   account_id=e.account_id, basis=basis, **u), actor=actor)


def _ended(tx, actor, e, usage, facts=None, usage_total=False, missing=None):
    _ledger(tx, actor, e, usage, usage_total)
    e = _finish(tx, actor, e, facts)
    ended = _event(tx, 'execution.ended', e, actor, _end_payload(e, facts))
    with _after(tx, ended):
        if missing is not None:
            return _respond(tx, actor, e, 'execution %s ended (%s), %s' % (
                e.id, e.exit_reason, missing), 'import', no_import=True)
        return _respond(tx, actor, e, 'execution %s ended (%s)' % (e.id, e.exit_reason))


def _import_once(e, import_revision):
    """`import_revision` is written once, by the end that imported (T-051 §5)."""
    if e.import_revision is not None:
        raise ValueError('%s already recorded its import %s' % (e.id, e.import_revision))
    if import_revision is not None and e.seed_revision is None:
        raise ValueError('%s was never seeded: it has nothing to import' % e.id)


def _missing_import(e, import_revision, no_import):
    """Why a seeded execution's clean end has no import (T-051 §7), or None."""
    if e.seed_revision is None or import_revision is not None:
        return None
    return 'no import: %s' % (no_import or 'none was made')


def lost(tx, *, actor, execution_id, reason, facts=None, resume_failed=False):
    """Nothing is watching and nothing is collectable: LOST -> ENDED_KILLED,
    charged (a process may have run and done anything)."""
    e = lifecycle.load(tx, entities.Execution, execution_id).entity
    to_lost = {'INTENT': 'spawn_unconfirmed', 'STARTING': 'start_timeout',
               'RUNNING': 'heartbeat_missing'}
    if e.state in to_lost:
        e = _fire(tx, e.id, to_lost[e.state], actor, reason)
    if e.state != 'LOST':
        raise lifecycle.IllegalTrigger('execution', e.state, 'lost', 'not a live process')
    e = _fire(tx, e.id, 'reconciled_kill', actor, reason,
              {'exit_reason': 'lost', 'charged': not resume_failed, 'ended_at': _now_iso(),
               'stop_reason': 'resume_failed' if resume_failed else e.stop_reason,
               'hook_token_hash': None, 'broker_token_hash': None})
    return _ended(tx, actor, e, None, facts)


def _respond(tx, actor, e, why, failure_class='execution', no_import=False):
    """The task's (and for a stop, the mission's) response to *e* ending. A clean
    end with no import (*no_import*) cannot be verified or merged: charged (§7)."""
    t = lifecycle.load(tx, entities.Task, e.task_id).entity
    out = {'execution_id': e.id, 'state': e.state, 'charged': e.charged}
    if t.state != 'RUNNING':
        return {**out, 'task_state': t.state}
    if e.state == 'ENDED_OK' and not no_import:
        t = lifecycle.fire(tx, entities.Task, t.id, 'execution_succeeded', actor=actor,
                           reason='%s; verifying' % why)[0].entity
    elif e.state == 'ENDED_REJECTED':
        t = lifecycle.fire(tx, entities.Task, t.id, 'execution_failed_final', actor=actor,
                           reason='%s: the action it needed was rejected' % why,
                           fields={'failure_class': 'rejected'})[0].entity
    elif e.charged is False:
        t = lifecycle.fire(tx, entities.Task, t.id, 'execution_failed_retry', actor=actor,
                           reason='%s; not charged (%s)' % (why, e.stop_reason or 'resource')
                           )[0].entity
    else:
        t = charged_failure(tx, actor, t, 'execution_failed_retry', 'execution_failed_final',
                            failure_class, why).entity
    return {**out, 'task_state': t.state}


def charged_failure(tx, actor, t, retry, final, failure_class, why):
    """P3.5's rule with P11's count (D9): retry while charged attempts remain,
    else FAILED."""
    used = charged_attempts(tx, t.id)
    if used < t.max_attempts:
        return lifecycle.fire(tx, entities.Task, t.id, retry, actor=actor,
                              reason=why + '; retrying')[0]
    return lifecycle.fire(tx, entities.Task, t.id, final, actor=actor,
                          reason=why + '; %d attempts used' % used,
                          fields={'failure_class': failure_class})[0]


# ── control: stop, pause, e-stop (§13) ──────────────────────────────────────

def stop(tx, *, actor, execution_id, reason, stop_reason='user'):
    """Stop one execution: a live process -> STOPPING (the manager halts it at a
    boundary, then kills it by identity); none -> ended here. Stopping what is
    already stopping or ended is an invalid transition: nothing changes."""
    if stop_reason not in entities.STOP_REASONS:
        raise ValueError('unknown stop reason %r' % (stop_reason,))
    if stop_reason in BLOCKING:
        # a blocking reason is a refusal's, made where the mission is in hand (refuse)
        raise ValueError('%r is not a stop reason' % (stop_reason,))
    e = lifecycle.load(tx, entities.Execution, execution_id).entity
    if e.state in ('INTENT', 'PAUSED', 'AWAITING_APPROVAL'):
        return refuse(tx, actor=actor, execution_id=e.id, reason=reason,
                      stop_reason=stop_reason)
    e = _fire(tx, e.id, 'stop', actor, reason, {'stop_reason': stop_reason})
    return {'execution_id': e.id, 'state': e.state}


def _live(tx, **eq):
    return [r.entity for r in tx.where(entities.Execution, **eq) if r.entity.state in LIVE
            and r.entity.state not in ('STOPPING', 'LOST')]


def stop_execution(tx, *, actor, missions, execution_id):
    """The user stops one execution; its mission waits for them (`block`)."""
    _user(actor)
    out = stop(tx, actor=actor, execution_id=execution_id, reason='stopped by the user')
    e = lifecycle.load(tx, entities.Execution, execution_id).entity
    _block(tx, actor, missions, e.mission_id, 'execution %s stopped by the user' % e.id)
    return out


def stop_mission(tx, *, actor, missions, mission_id):
    """The user stops every live execution of a mission, which then waits."""
    _user(actor)
    lifecycle.load(tx, entities.Mission, mission_id)
    done = [stop(tx, actor=actor, execution_id=e.id, reason='mission stopped by the user')
            for e in _live(tx, mission_id=mission_id)]
    _block(tx, actor, missions, mission_id, STOPPED_BY_USER)
    return {'mission_id': mission_id, 'stopped': [d['execution_id'] for d in done]}


def _block(tx, actor, missions, mission_id, why):
    m = lifecycle.load(tx, entities.Mission, mission_id).entity
    if m.state == 'EXECUTING':
        missions._fire(tx, m.id, 'block', actor=actor, reason=why)


def _user(actor):
    if actor.kind != 'user_device':
        raise authorization.NotPermitted('only a user device stops executions')


def estop(tx, *, actor, missions):
    """The e-stop, recorded (the sentinel was written before this command, by
    the caller): every live execution stops now, every mission with live work
    waits, and `core.estopped` says who and what."""
    if actor.kind not in ('user_device', 'system'):
        raise authorization.NotPermitted('only a user device or Core engages the e-stop')
    killed, missions_hit = [], set()
    for e in _live(tx):
        stop(tx, actor=actor, execution_id=e.id, reason='emergency stop', stop_reason='estop')
        killed.append(e.id)
        missions_hit.add(e.mission_id)
    for mid in sorted(missions_hit):
        _block(tx, actor, missions, mid, ESTOPPED)
    tx.append(new_event('core.estopped', Ref('principal', actor.id), actor,
                        payload={'killed': killed}))
    return {'stopped': killed}


def rearm(tx, *, actor, step_up=None):
    """Record the e-stop being cleared (the caller removes the sentinel after
    this commits). Only a user device; from a paired one, only with its PIN
    (D10, V2-3 resolved 2026-10-15: a local client re-arms by being local)."""
    _user(actor)
    if not authorization._step_up_valid(tx, actor, step_up):
        from ..domain.guards import GuardResult
        raise lifecycle.GuardFailed('core', 'disarmed', 'armed', 'rearm', GuardResult(
            'step_up', False, 're-arming from a paired device needs a valid step-up proof'))
    tx.append(new_event('core.rearmed', Ref('principal', actor.id), actor, payload={}))
    return {'armed': True}


def pause_work(tx, *, actor, mission_id):
    """A paused mission's running executions are asked to halt at their next
    tool boundary (RUNNING -> PAUSING)."""
    done = []
    for r in tx.where(entities.Execution, mission_id=mission_id):
        if r.entity.state == 'RUNNING':
            _fire(tx, r.entity.id, 'pause_requested', actor, 'the mission was paused')
            done.append(r.entity.id)
    return {'pausing': done}


def pause_timed_out(tx, *, actor, execution_id):
    e = lifecycle.load(tx, entities.Execution, execution_id).entity
    e = _fire(tx, e.id, 'pause_timeout', actor, 'no tool boundary before the pause timeout',
              {'stop_reason': 'pause_timeout'})
    return {'execution_id': e.id, 'state': e.state}


# ── hand-off (p12-design-gate §10.1) ────────────────────────────────────────

#: why Core hands an execution off -> the stop reason it records
HANDOFF_CAUSES = ('pressure', 'limit', 'ceiling')


def request_handoff(tx, *, actor, execution_id, stop_reason, reason):
    """Core decided a running execution should continue in a fresh one:
    RUNNING -> HANDING_OFF; the manager halts it at the next tool call."""
    if stop_reason not in HANDOFF_CAUSES:
        raise ValueError('a hand-off is for %s, not %r' % (', '.join(HANDOFF_CAUSES),
                                                           stop_reason))
    e = lifecycle.load(tx, entities.Execution, execution_id).entity
    e = _fire(tx, e.id, 'pressure_or_account_change', actor, reason,
              {'stop_reason': stop_reason})
    return {'execution_id': e.id, 'state': e.state}


def handoff_execution(tx, *, actor, execution_id):
    """The user asks for a running execution to continue in a fresh session."""
    _user(actor)
    e = lifecycle.load(tx, entities.Execution, execution_id).entity
    e = _fire(tx, e.id, 'user_handoff', actor, 'the user asked for a fresh session',
              {'stop_reason': 'handoff_user'})
    return {'execution_id': e.id, 'state': e.state}


def no_progress(tx, e, end_state):
    """Why the pressure hand-off of *e* must not continue (ADR-0047 §5), or None.

    Only a continuation handing off for pressure is judged. It made progress
    when its measured end state is one no earlier link of its chain (the whole
    `handoff_from` ancestry, so A -> B -> A is caught) ended in. Read from the
    Execution rows, never from a checkpoint (p12-design-gate §8.3). An end
    state that could not be measured is no progress: guards fail closed."""
    from ..execution import pressure
    if e.stop_reason != 'pressure' or e.handoff_from is None:
        return None
    chain, cur = [], e.handoff_from
    while cur is not None:
        prev = lifecycle.load(tx, entities.Execution, cur).entity
        chain.append(prev)
        cur = prev.handoff_from
    earlier = [x.end_state_digest for x in chain if x.end_state_digest is not None]
    # the artifacts it recorded count too (clause 5 (ii)); its own checkpoint is
    # derived after this guard, so it is never among them
    if pressure.progressed(end_state, artifacts_of(tx.conn, e), earlier):
        return None
    why = ('its end state could not be measured' if end_state is None else
           'it ended in a state an earlier link of its chain already ended in')
    return ('context insufficient: a pressure continuation with no progress over the %d '
            'earlier link(s) of its chain (%s); now: %s; before: %s; charged'
            % (len(chain), why, pressure.describe(e.context),
               pressure.describe(chain[0].context)))


def record_handoff(tx, *, actor, policy, missions, router, execution_id, now, exit_code=None,
                   usage=None, adapter_state=None, final_offset=None, facts=None,
                   usage_total=False, import_revision=None, no_import=None):
    """The process of a HANDING_OFF execution is gone: in one transaction its
    checkpoint, HANDING_OFF -> ENDED_HANDOFF (uncharged), and the continuation
    (P9, P10, a new INTENT with `handoff_from`). The task and the mission do
    not move unless there is no continuation (then the task is READY again,
    uncharged). A seeded execution hands off its *import_revision*, which its
    continuation is seeded from; without one there is no continuation, and the
    hand-off is the charged failure of class `import` (K3, T-051 §7, owner A)."""
    from ..execution.handoff import continue_task
    e = lifecycle.load(tx, entities.Execution, execution_id).entity
    if e.state != 'HANDING_OFF':
        raise lifecycle.IllegalTrigger('execution', e.state, 'checkpoint_written',
                                       'the execution is not handing off')
    _import_once(e, import_revision)
    missing = _missing_import(e, import_revision, no_import)
    if final_offset is not None and final_offset > e.stream_offset:
        tx.update(entities.Execution, e.id, {'stream_offset': final_offset}, actor=actor)
    end_state = (facts or {}).get('end_state')
    guarded = None if missing else no_progress(tx, e, end_state)
    refused = missing or guarded
    e = _fire(tx, e.id, 'checkpoint_written', actor,
              refused or 'handed off (%s): the checkpoint is written' % e.stop_reason,
              {'exit_reason': 'handoff', 'exit_code': exit_code, 'charged': refused is not None,
               'ended_at': _now_iso(), 'hook_token_hash': None, 'broker_token_hash': None,
               'end_state_digest': end_state,
               'import_revision': import_revision,
               'adapter_state': dict(adapter_state) if adapter_state else e.adapter_state})
    _ledger(tx, actor, e, usage, usage_total)
    e = _finish(tx, actor, e, dict(facts or {}, context_insufficient=guarded) if guarded
                else facts)
    ended = _event(tx, 'execution.ended', e, actor, _end_payload(e, facts))
    with _after(tx, ended):
        if refused is not None:
            # ADR-0047 §5 and T-051 §7: no continuation; the attempt is spent and the
            # ordinary retry (a fresh execution) or FAILED -> replan takes over
            t = lifecycle.load(tx, entities.Task, e.task_id).entity
            if t.state == 'RUNNING':
                t = charged_failure(tx, actor, t, 'execution_failed_retry',
                                    'execution_failed_final',
                                    'import' if missing else 'context_insufficient',
                                    'execution %s: %s' % (e.id, refused)).entity
            return {'execution_id': e.id, 'state': e.state, 'continuation': None,
                    'refused': refused, 'task_state': t.state}
        nxt = continue_task(tx, actor=actor, policy=policy, missions=missions, router=router,
                            execution=e, now=now)
    return {'execution_id': e.id, 'state': e.state, 'continuation': nxt['execution_id'],
            'refused': nxt['refused']}


def approval_answered(tx, *, actor, execution_id):
    """An execution waiting on an action approval: REJECTED or EXPIRED ends it
    (ENDED_REJECTED); anything else leaves it waiting (the manager resumes it
    once APPROVED)."""
    e = lifecycle.load(tx, entities.Execution, execution_id).entity
    if e.state != 'AWAITING_APPROVAL':
        return {'execution_id': e.id, 'state': e.state}
    a = _approval(tx.conn, e)
    if a is None or a.state not in ('REJECTED', 'EXPIRED', 'SUPERSEDED'):
        return {'execution_id': e.id, 'state': e.state, 'approval': a and a.state}
    e = _fire(tx, e.id, 'rejected', actor, 'approval %s %s' % (a.id, a.state.lower()),
              {'exit_reason': 'rejected', 'charged': True, 'ended_at': _now_iso(),
               'hook_token_hash': None, 'broker_token_hash': None})
    _ledger(tx, actor, e, None)
    e = _finish(tx, actor, e, None)         # its session; no checkpoint (P9's decision is it)
    ended = _event(tx, 'execution.ended', e, actor, _end_payload(e))
    with _after(tx, ended):
        return _respond(tx, actor, e, 'execution %s: approval %s' % (e.id, a.state.lower()))


def _approval(conn, e):
    got = [r.entity for r in rows.where(conn, entities.Approval, task_id=e.task_id)
           if r.entity.kind == 'action' and r.entity.execution_id == e.id]
    return got[-1] if got else None


def _granted(a, at):
    """Whether the approval *a* still grants its action at the ISO instant *at*."""
    if a is None or a.state not in ('APPROVED', 'CONSUMED'):
        return False
    if a.expires_at is None:
        return False                       # Q354: no deadline is never granted (fail closed)
    expiry = instants.instant(a.expires_at)
    return expiry is not None and expiry > instants.instant(at)


def waiting_approval(conn, e):
    """The action approval an AWAITING_APPROVAL execution waits on, or None."""
    return _approval(conn, e)


# ── the hook (§10.4) ────────────────────────────────────────────────────────

_DELETES = frozenset(('remove-item', 'ri', 'rm', 'del', 'erase', 'rd', 'rmdir'))
# en, em and horizontal bar typed for a hyphen: the shell parses `–r` as the switch -r
_DASHES = {0x2013: '-', 0x2014: '-', 0x2015: '-'}
# Windows shim suffixes: rm.bat, rd.cmd, del.com and git.cmd name the same programs as rm, rd, del, git
_SHIM = re.compile(r'\.(exe|cmd|bat|com)$')
# a splat (@p, @{...}), a variable as the program (& $x, . $x) or as a dash switch (-$x)
_EXPR = re.compile(r'(?:^|[\s;|(])(?:@(?:\w|\{)|[&.]\s*\(?\s*\$|-\$\w)')
# deleters that always remove recursively, with or without a switch
_ALWAYS = frozenset(('rimraf',))
# a call's arguments: a quoted span may hold a ; (a path), anything else stops at ; or a line end
_CALL_ARGS = r'(?:\'[^\']*\'|"[^"]*"|[^;\'"\r\n])*'
# recursive removal by a .NET or node call, matched on the lowered command text
_RECURSIVE_CALLS = {
    'Directory.Delete': re.compile(r'directory\]?(?:::|\.)delete\(' + _CALL_ARGS + r',\s*\$true\s*\)'),
    'fs.rm': re.compile(r'\b(?:rm|rmsync|rmdirsync)\s*\(' + _CALL_ARGS + r'recursive\s*:\s*true'),
}
# a path that is absolute (`/bin/rm`, `C:\tools\rm.exe`): its program counts anywhere in the words
_ABSOLUTE = re.compile(r'(?:[a-z]:)?[\\/]')
# a shell word: a quoted span (which may hold spaces or separators) stays one word
_WORD = re.compile(r'(?:"[^"]*"|\'[^\']*\'|[^\s;|&(){},+=\'"])+')


# cmd's escape character, with the line end it joins; inside quotes it is a character like any other
_CARET = re.compile(r'''("[^"]*"|'[^']*')|\^(?:\r?\n)?''')


def _uncaret(text):
    """*text* as cmd reads it: `^del` and `r^d` are del and rd."""
    return _CARET.sub(lambda m: m.group(1) or '', text)


def _base(word):
    """The program name a command word stands for: quotes, shim suffix and path dropped."""
    return re.split(r'[\\/]', _SHIM.sub('', re.sub(r'["\'`]', '', word)))[-1]


def _slash_s(word):
    """cmd's /s switch, alone or joined to others (`/s/q`): a word of only switches that includes /s."""
    return bool(re.fullmatch(r'(/[a-z])+', word)) and '/s' in re.findall(r'/[a-z]', word)


def _recurse_switch(word):
    """A word that switches recursion on: a POSIX short cluster of rm's switches holding r (`-rf`,
    `-dir`), a GNU long prefix of --recursive (`--r`, `--rec`), or a PowerShell prefix of -Recurse
    (`-re`, `-Recurse`, `-Recurse:$true`) unless set to $false. `-Force`, `-Filter`, `-LiteralPath`
    have letters or a shape that none of these match."""
    name, _, value = word.partition(':')
    if re.fullmatch(r'-[firdv]*r[firdv]*', name):
        return True
    if name.startswith('--'):
        return len(name) > 2 and 'recursive'.startswith(name[2:])
    return len(name) > 2 and 'recurse'.startswith(name[1:]) and value != '$false'


def _short_letters(word):
    """The letters of a POSIX short cluster (`-fdn`); -e takes the rest of its word as the value (`-enode`)."""
    return word[1:].partition('e')[0] if re.fullmatch(r'-[a-z]+', word) else ''


def _git_clean(text):
    """Whether a git clean in *text* removes directories by force. Each command is judged on its own
    flags: words after `clean`, up to `--`; -n and --dry-run remove nothing; the word after -e is a pattern."""
    for segment in re.split(r'[;&|(){}\r\n]+', text):
        words = [_SHIM.sub('', re.sub(r'["\'`]', '', w)) for w in segment.split()]
        names = [_base(w) for w in words]
        if 'clean' not in names or 'git' not in names[:names.index('clean')]:
            continue
        flags, args = [], iter(words[names.index('clean') + 1:])
        for w in args:
            if w == '--':
                break
            if w in ('-e', '--exclude'):
                next(args, None)
            else:
                flags.append(w)
        if any(w == '--dry-run' or 'n' in _short_letters(w) for w in flags):
            continue
        force = any(w == '--force' or 'f' in _short_letters(w) for w in flags)
        if force and any(w == '--directory' or 'd' in _short_letters(w) for w in flags):
            return True
    return False


def _force_switch(word):
    """PowerShell -Force by any prefix from -f, unless set to $false (so -Filter is not force)."""
    name, _, value = word.partition(':')
    return re.fullmatch(r'-f(?:o(?:r(?:c(?:e)?)?)?)?', name) is not None and value != '$false'


def _other_deleter(names, words, text):
    """A recursive or forced deleter outside _DELETES, named by what it removes: rimraf, rmtree in
    Python, find -delete, robocopy /MIR or /PURGE, git clean with both -f and -d (any order, joined
    or apart). Returns the name, else None."""
    if names & _ALWAYS:
        return sorted(names & _ALWAYS)[0]
    if 'rmtree' in text:
        return 'rmtree'
    for name, pattern in _RECURSIVE_CALLS.items():
        if pattern.search(text):
            return name
    if 'find' in names and '-delete' in words:
        return 'find'
    if 'robocopy' in names and {'/mir', '/purge'} & set(words):
        return 'robocopy'
    if _git_clean(text):
        return 'git'
    return None


# the call operator & before a computed program: ( , $( or a $variable, at the start of a command (a
# separator or an opening bracket before it), not an & inside an argument (`m & (1 << 3)`)
_CALL_OP = re.compile(r'(?:^|[;|&(){}=\r\n])\s*(?:&(?!&)|\.(?!\.))\s*["\']?(?:\(|\$)')
# an `=` inside an argument (`--format=&$x`, `echo key=&(x)`: a parameter, or a bare word after the
# command) is not a call; any other `=` before one (`$x = & ...`, `[object]$r = & ...`, `@{k=& ...}`)
# starts it: forms not listed here fail closed
_PARAM = re.compile(r'-{1,2}[A-Za-z]')
_BARE = re.compile(r'[A-Za-z_][\w.:-]*')
_RUN_EXPR = re.compile(r'(?<![\w-])(iex|invoke-expression)(?![\w-])([^;&|\r\n]*)')
# every leading assignment (`$a = $b += `, compound or plain); a quoted value is not stripped: the
# quote opens a string, so `$x = "iex hello"` keeps `iex` inside it
_ASSIGN = re.compile(r'^(?:\s*\$[\w:.]+\s*(?:[-+*/%]|\?\?)?=(?!\s*["\'])\s*)+')
# a braced name (`${x}`) is masked to the same length before the statement start is found, so
# its `}` is not read as a separator
_BRACED = re.compile(r'\$\{[^}]*\}')
_PLAIN_LITERAL = re.compile(r'''\s*(?:'[^'$`]*'|"[^"$`]*")\s*''')


def _call_op(text):
    for m in _CALL_OP.finditer(text):
        if text[m.start()] != '=':
            return True
        start = max(text.rfind(c, 0, m.start()) for c in ';|&(){}\r\n')
        lhs = re.split(r'[=,]', text[start + 1:m.start()])[-1]
        words = lhs.split()
        if not words or not (_PARAM.match(words[-1])
                             or len(words) > 1 and _BARE.fullmatch(words[-1])):
            return True
    return False


def _computed_program(text):
    """A run of a computed program: `&` before ( , $( or $var, or iex / Invoke-Expression at a program
    position whose argument is not a plain literal with no delete word (piped input counts as computed).
    Returns the name, else None."""
    if _call_op(text):
        return '&'
    masked = _BRACED.sub(lambda g: '$' + '_' * (len(g.group()) - 1), text)
    for m in _RUN_EXPR.finditer(text):
        start = max(masked.rfind(c, 0, m.start()) for c in ';&|(){}\r\n')
        # an assignment runs it too (`$x = iex ...`); `--format=iex` is an argument
        lead = _ASSIGN.sub('', masked[start + 1:m.start()])
        if m.group(1) not in _programs(lead + m.group(1)):
            continue
        arg = m.group(2)
        if _PLAIN_LITERAL.fullmatch(arg):
            # a literal is a command too: judged as one, and a bare delete word in it still counts
            named = {re.split(r'[\\/]', w)[-1].removesuffix('.exe') for w in re.split(r'[\s\'",+]+', arg)}
            if not named & _DELETES and _judge_command(arg.strip(' \t\'"')) is None:
                continue
        return m.group(1)
    return None


def _text_of(value):
    """A command field as text: a string, or an argv with nested lists flattened and scalars as str,
    joined by spaces. Cut just past the input cap, so a longer one is judged oversize by the caller."""
    parts, stack, size = [], [value], 0
    while stack and size <= _MAX_COMMAND_LENGTH:
        item = stack.pop()
        if isinstance(item, list):
            stack.extend(reversed(item))
        elif item is not None and not isinstance(item, dict):
            parts.append(str(item))
            size += len(parts[-1])
    return ' '.join(parts)[:_MAX_COMMAND_LENGTH + 1]


def _command_text(tool_input):
    """Every command-shaped string of the input, joined: the stored command identity. A list field
    (an argv) contributes its string items."""
    if not isinstance(tool_input, dict):
        return tool_input
    parts = []
    for field in COMMAND_FIELDS:
        value = tool_input.get(field)
        parts.extend(value if isinstance(value, list) else [value])
    return ' '.join(p for p in parts if isinstance(p, str))


def _command_units(tool_input):
    """Each command field judged on its own, with the argv in `args` appended to every one, so
    `command: rm` with `args: [-rf, x]` is still one command while `echo del` and `cp -r` in two fields
    stay two."""
    if not isinstance(tool_input, dict):
        return [tool_input]
    argv = _text_of(tool_input.get('args'))
    units = [' '.join(filter(None, (_text_of(tool_input.get(f)), argv)))
             for f in COMMAND_FIELDS if f != 'args' and _text_of(tool_input.get(f))]
    return units or [argv]


# a word after which a program can stand: shells and their switches, privilege and env wrappers, find -exec
_WRAPPERS = frozenset((
    'sudo', 'doas', 'env', 'nohup', 'nice', 'time', 'timeout', 'stdbuf', 'busybox', 'xargs', 'exec',
    'command', 'builtin', 'eval', 'cmd', 'powershell', 'pwsh', 'bash', 'sh', 'zsh', 'dash', 'start',
    'call', 'runas', 'do', 'then', 'else', 'elif', 'if', 'while', 'until', '!', '-exec', '-execdir',
    '-ok', '-okdir'))


def _programs(text):
    """Names that can stand as a program: the first word of each command (commands split on ; & | ( ) { }
    and newlines) and every word after a wrapper, so `sudo rm` and `cmd /c rd` count. An argument such
    as the rm in `git rm` or the del in `cp -r src/del` does not."""
    names = set()
    for segment in re.split(r'[;&|(){}\r\n]+', text):
        wrapped = False
        for i, word in enumerate(w for w in re.split(r'[\s,+]+', segment) if w):
            name = _base(word)
            if i == 0 or wrapped:
                names.add(name)
            # a wrapper starts a program position only where one can stand (or is a -exec style switch):
            # `cp -r src/time out/del` has no wrapper, so del there is an argument
            if name in _WRAPPERS and (i == 0 or wrapped or word.startswith('-')):
                wrapped = True
    return names


def _leads_command(text, pos):
    """Whether the word at pos opens its command: nothing before it on the command, or one wrapper right
    before it (`sudo git`). `sudo -u git` is not: there git is the argument of -u."""
    head = re.split(r'[;&|(){}\r\n]', text[:pos])[-1].split()
    return not head or re.split(r'[\\/]', re.sub(r'["\'`]', '', head[-1]).removesuffix('.exe'))[-1] in _WRAPPERS


# an input longer than this is destructive without a look: the floor cannot judge what it does not parse
_MAX_COMMAND_LENGTH = 64 * 1024


def _recursive_delete(tool, tool_input):
    """The destructive action of a capped call that deletes recursively or by force, else None. Each
    command field is judged on its own (see _command_units) and the first hit wins. An input over
    _MAX_COMMAND_LENGTH is destructive. A token check, not a parser: a delete word with a recurse
    switch (see _recurse_switch, or `/s` also joined as `/s/q`), or -Force on Remove-Item (_force_switch),
    or a delete word with a splat, a variable as program or switch, or iex (_EXPR), or a deleter in
    _other_deleter. The capped tools are canonical's (a shell, or any tool with a command-shaped field,
    so Monitor and Bash are covered). A deny here is only ever stricter, and an approval cannot run
    what the locked DENY refuses."""
    if not needs_command_cap(tool, tool_input, True):
        return None
    cmd = _command_text(tool_input)
    if not isinstance(cmd, str):
        return None
    if len(cmd) > _MAX_COMMAND_LENGTH:
        return Action(action_class='destructive', target='oversize', argv=_stored_command(cmd, tool))
    units = _command_units(tool_input)
    if any(len(u) > _MAX_COMMAND_LENGTH for u in units):
        return Action(action_class='destructive', target='oversize', argv=_stored_command(cmd, tool))
    for unit in units:
        target = _judge_command(unit)
        if target is not None:
            return Action(action_class='destructive', target=target, argv=_stored_command(cmd, tool))
    # a deleter split across fields (`find .` and `-delete`) is one command: judged on the joined fields
    units = [_uncaret(u) for u in units]
    joined = ' '.join(units).translate(_DASHES).lower()
    words = [re.sub(r'["\'`]', '', w).removesuffix('.exe') for w in _WORD.findall(joined)]
    other = _other_deleter({_base(w) for w in words}, words, joined)
    if other is not None:
        return Action(action_class='destructive', target=other, argv=_stored_command(cmd, tool))
    # one command split across fields (`command: rm`, `script: -rf x`): a delete program at a program
    # position in any field with a recurse or force switch anywhere is still one recursive delete. A
    # field cannot be told to be another command (`args: build -rf` is rm's, GNU rm takes switches after
    # paths), so `script: grep -r x` next to `command: rm notes.txt` is denied too: the safe side.
    lead = set().union(*(_programs(u.translate(_DASHES).lower()) for u in units)) & _DELETES
    if lead and len(units) > 1:
        words = [re.sub(r'["\'`]', '', w) for w in _WORD.findall(_uncaret(cmd).translate(_DASHES).lower())]
        force = bool(lead & {'remove-item', 'ri'}) and any(_force_switch(w) for w in words)
        if force or any(_recurse_switch(w) or _slash_s(w) for w in words):
            return Action(action_class='destructive', target=sorted(lead)[0], argv=_stored_command(cmd, tool))
    return None


def _judge_command(cmd):
    """The name of the destructive program in one command string, else None."""
    # PowerShell joins adjacent quoted and backticked fragments into one word (`de"l"`, `d`el`); a
    # program named by path or module (`C:\tools\rm.exe`, `/usr/bin/rm`) is judged by its basename
    text = cmd.translate(_DASHES).lower()
    spans = [(m.start(), m.group()) for m in _WORD.finditer(text)]
    words = [_SHIM.sub('', re.sub(r'["\'`]', '', w)) for _, w in spans]
    names = {_base(w) for w in words}
    # A bare delete word counts wherever it stands (an env prefix, su -c or wsl must not hide it); only
    # two argument shapes are dropped: git's own `rm` subcommand (git leading its command), and a
    # relative path whose last part is a delete name (`src/del`). An absolute path (`/bin/rm`) counts.
    at_program = _programs(text)
    progs = set()
    for i, w in enumerate(words):
        name = _base(w)
        if name not in _DELETES or (i and words[i - 1] == 'git' and _leads_command(text, spans[i - 1][0])):
            continue
        if name != w and name not in at_program and not _ABSOLUTE.match(w):
            continue
        progs.add(name)
    target = None
    if progs:
        force = bool(progs & {'remove-item', 'ri'}) and any(_force_switch(w) for w in words)
        if force or any(_recurse_switch(w) or _slash_s(w) for w in words):
            target = sorted(progs)[0]
        elif _EXPR.search(text) or names & {'iex', 'invoke-expression'}:
            target = sorted(progs)[0]
    if target is None:
        # a quoted command (`bash -c "rm -rf x"`) is one word here: judged as the command it holds
        for quoted in re.findall(r'"([^"]*\s[^"]*)"|\'([^\']*\s[^\']*)\'', text):
            inner = _judge_command(quoted[0] or quoted[1])
            if inner is not None:
                return inner
    found = target or _other_deleter(names, words, text) or _computed_program(text)
    plain = _uncaret(cmd)
    return found if found is not None or plain == cmd else _judge_command(plain)


#: refusals by policy that stop an execution for its owner: in a row (an allowed call ends the
#: run) and in one execution; the two numbers Claude Code itself hands control back at
DENIALS_IN_A_ROW, DENIALS_TOTAL = 3, 20


def _denials(conn, execution_id):
    """(in a row, in total) policy denials in the hook answers recorded since the limit last
    stopped this execution: read from the events, so a restarted Core counts the same."""
    run = total = 0
    unbroken = True
    for (raw,) in conn.execute("SELECT payload FROM events WHERE subject_kind = 'execution' AND "
                               "subject_id = ? AND type = 'execution.hook' ORDER BY seq DESC",
                               (execution_id,)):
        try:
            p = json.loads(raw)
        except (ValueError, RecursionError):
            continue                    # a damaged row says nothing, and must not fail every later call
        if not isinstance(p, dict):
            continue
        if p.get('denial_limit'):
            break
        if p.get('by_policy'):
            total += 1
            run += unbroken
        elif p.get('decision') == 'allow':
            unbroken = False
    return run, total


def _denied(tx, actor, policy, e, seq, reason, chip):
    """A call policy refused. At the limit the execution is halted for its owner: its mission
    takes the `pause` edge (an execution alone would be resumed on the next pass) and it goes
    PAUSING, so the halt ends in PAUSED and a resume continues it."""
    run, total = _denials(tx.conn, e.id)
    run, total = run + 1, total + 1
    if run < DENIALS_IN_A_ROW and total < DENIALS_TOTAL:
        return _hook_answer(tx, actor, e, seq, 'deny', reason, chip, by_policy=True)
    from . import resources
    why = resources.cut_bound(tx, '%s%d tool calls refused by policy (%d in a row); last: %s '
                              '(%s): %s' % (DENIAL_PAUSE, total, run, chip['label'],
                                            chip['action_class'], reason), 500)
    if lifecycle.load(tx, entities.Mission, e.mission_id).entity.state == 'EXECUTING':
        Missions(policy=policy).pause(tx, actor=actor, mission_id=e.mission_id, reason=why)
    _fire(tx, e.id, 'pause_requested', actor, why)
    return _hook_answer(tx, actor, e, seq, 'halt', why, chip, by_policy=True, denial_limit=True)


def serve_hook(tx, *, actor, policy, execution_id, seq, request, canon, cwd_ok, branch_ok,
               disarmed, command_eligibility=None, remember=None):
    """Answer one hook request: (decision, reason) with decision allow | deny |
    halt. `canon` is (actions, unclassified) from the canonicaliser; `cwd_ok`,
    `branch_ok` and `remember` (`remember_key`) are the manager's reads of the
    world (outside this transaction). Records every P9 decision; moves the execution on an ASK."""
    e = lifecycle.load(tx, entities.Execution, execution_id).entity
    actions, unclassified = canon
    destructive = _recursive_delete((request or {}).get('tool'), (request or {}).get('input'))
    if destructive is not None:                          # judged alongside, never instead of, canonical's
        actions = [destructive] + list(actions)
    first = actions[0] if actions else None
    tok = (request or {}).get('token')
    authentic = bool(e.hook_token_hash and isinstance(tok, str) and hmac.compare_digest(
        token_hash(tok).encode(), e.hook_token_hash.encode()))
    if seq <= e.hook_seq:
        # fyq1556: the first answer to this request stands, and its call may be running now; fyq1617
        # (T-2779 F1, F2): that is said in any state, and only to the holder of the token
        return dict(_hook_answer(tx, actor, e, None, 'halt',
                                 'request %d was already answered' % seq), call_runs=authentic)
    if not authentic:
        return _hook_answer(tx, actor, e, None, 'halt', 'the request is not this execution\'s')
    if e.state not in ('STARTING', 'RUNNING'):
        return _hook_answer(tx, actor, e, None, 'halt', 'the execution is %s' % e.state)
    act = _current(first)
    if disarmed:
        return _hook_answer(tx, actor, e, seq, 'halt', 'emergency stop', act)
    if e.state == 'STARTING':
        e = _fire(tx, e.id, 'first_output', actor, 'the process asked its first question')
    why = binding(tx.conn, e)
    if why is not None:
        stop(tx, actor=actor, execution_id=e.id, reason=why, stop_reason='binding')
        return _hook_answer(tx, actor, e, seq, 'halt', why, act)
    if not cwd_ok:
        return _hook_answer(tx, actor, e, seq, 'halt', 'the working directory is outside %s'
                            % e.workdir, act)
    if not branch_ok:
        return _hook_answer(tx, actor, e, seq, 'halt', 'HEAD is not branch %s' % e.branch, act)
    held = peer_hold.take(e.id)
    if held is not None:
        # fyq1592 (Q246): owner text held for this boundary: the call is denied, the text
        # delivered once (a second request gets none), and the worker retries the call if needed
        return _hook_answer(tx, actor, e, seq, 'deny', 'the owner sent a message while you '
                            'worked: %s (this call was not run; retry it if still needed)' % held,
                            act)
    worst, reasons, asked = 'allow', [], None
    approved = bool(actions)
    denier = asker = None          # the action that decided the answer; the chip names it
    tool, tool_input = (request or {}).get('tool'), (request or {}).get('input')
    capped = needs_command_cap(tool, tool_input, unclassified) and not (
        isinstance(command_eligibility, Allowed) and command_eligibility.row_id)
    if len(actions) != 1 or destructive is not None or not plain_command(tool, tool_input):
        remember = None
    for a in actions:
        got = authorization.evaluate_action(tx, actor=actor, policy=policy,
                                            execution_id=e.id, action=a,
                                            unclassified=unclassified and a is not destructive,
                                            capped=capped, remember=remember)
        approved = approved and got['decision'] == 'ALLOW' and bool(got.get('approval_id'))
        if got['decision'] == 'DENY':
            worst = 'deny'
            denier = a if denier is None else denier
            reasons.append(_reason(tx, got))
        elif got['decision'] == 'ASK':
            if asked is None:
                asked, asker = got, a
            reasons.append(_reason(tx, got))
    if worst == 'deny':
        return _denied(tx, actor, policy, e, seq, '; '.join(reasons), _current(denier))
    if asked is not None:
        _fire(tx, e.id, 'hook_asked', actor, 'waiting for approval %s' % asked['approval_id'])
        return _hook_answer(tx, actor, e, seq, 'halt', 'waiting for your approval (%s)'
                            % asked['approval_id'], _current(asker))
    # evaluate_action asks for every capped action: this holds a call that gave none
    if capped and not approved:
        return _hook_answer(tx, actor, e, seq, 'halt', 'command form needs review',
                            {'action_class': 'exec', 'label': 'command'})
    return _hook_answer(tx, actor, e, seq, 'allow', '', act)


#: a program -> the files, beside it or above it, that say what it runs
_BUILD_FILES = {
    **dict.fromkeys(('make', 'gmake'), ('GNUmakefile', 'makefile', 'Makefile')),
    **dict.fromkeys(('npm', 'yarn', 'pnpm', 'bun'), ('package.json',)),
    'just': ('justfile', 'Justfile', '.justfile'), 'task': ('Taskfile.yml', 'Taskfile.yaml'),
    'cargo': ('Cargo.toml', 'build.rs'), 'cmake': ('CMakeLists.txt',), 'mvn': ('pom.xml',),
    'gradle': ('build.gradle', 'build.gradle.kts'), 'gradlew': ('build.gradle', 'build.gradle.kts'),
    'rake': ('Rakefile',), 'tox': ('tox.ini', 'pyproject.toml'), 'nox': ('noxfile.py',),
    'invoke': ('tasks.py',), 'composer': ('composer.json',), 'deno': ('deno.json', 'deno.jsonc')}
REMEMBER_BYTES = 8 * 2 ** 20


def remember_key(cmd, cwd, workdir):
    """What a remembered yes to *cmd* is bound to besides its words: the folder, and the content
    of the project files it names or takes its orders from (Q482). None when one of them cannot
    be checked or lies outside *workdir*: such a yes is not remembered. Reads the disk, so never
    inside a transaction. The folder is part of it: the same words elsewhere run something else.
    ponytail: a file the command writes counts too, so its next run asks once more"""
    cwd, root = os.path.realpath(cwd), os.path.realpath(workdir)
    folder = os.path.normcase(os.path.relpath(cwd, root))
    words, names = shlex.split(cmd), []
    for i, w in enumerate(words):
        names += [w, w.split('::')[0], w.rpartition('=')[2]]
        if w[:1] == '-' and w[1:2] != '-':
            names.append(w[2:])                 # an option glued to its file: `-frules.mk`
        if i and words[i - 1] == '-m':
            names += [w.replace('.', '/') + '.py', w.replace('.', '/')]
    paths = [os.path.join(cwd, n) for n in names if n]
    above = [cwd]
    while above[-1] != root and os.path.dirname(above[-1]) != above[-1]:
        above.append(os.path.dirname(above[-1]))
    orders = {f for w in words for f in _BUILD_FILES.get(
        os.path.splitext(os.path.basename(w).lower())[0], ())}
    # a link is read before it is followed: looking at a share makes Windows log on to it
    if any(map(folders._leads_away, paths)):
        return None
    named_dirs = [p for p in paths if os.path.isdir(p)]
    paths += [os.path.join(d, f) for d in above + named_dirs for f in orders]
    paths += [os.path.join(d, '__main__.py') for d in named_dirs]
    if any(map(folders._leads_away, paths)):
        return None
    seen = hashlib.sha256()
    files = sorted({os.path.realpath(p) for p in paths if os.path.isfile(p)})
    inside = os.path.normcase(os.path.join(root, ''))
    for p in files:
        if not os.path.normcase(p).startswith(inside):
            return None
        try:
            with open(p, 'rb') as f:
                data = f.read(REMEMBER_BYTES + 1)
        except OSError:
            return None
        if len(data) > REMEMBER_BYTES:
            return None
        seen.update(p.encode('utf-8', 'surrogatepass') + b'\0' + hashlib.sha256(data).digest())
    return folder + '\n' + seen.hexdigest() if files else folder


def _reason(tx, got):
    d = rows.get(tx.conn, entities.PolicyDecision, got['policy_decision_id'])
    return d.entity.reason if d is not None else got['decision']


#: what a chip may name of a command, besides a host it took from a clear URL (P21 D6, I-F4):
#: a tool's name, and a verb from a short list per tool. Nothing else of an argument is ever
#: named: a value, a path, a header, a flag or a credential has no word here.
_TOOLS = frozenset((
    'git', 'npm', 'npx', 'yarn', 'pnpm', 'pip', 'pip3', 'python', 'python3', 'py', 'node',
    'perl', 'ruby', 'php', 'bash', 'sh', 'zsh', 'dash', 'fish', 'cmd', 'powershell', 'pwsh',
    'rm', 'mv', 'cp', 'mkdir', 'touch', 'rmdir', 'chmod', 'ln', 'ls', 'cat', 'head', 'tail',
    'wc', 'grep', 'rg', 'find', 'pwd', 'echo', 'which', 'curl', 'wget', 'ssh', 'scp', 'rsync',
    'sftp', 'terraform', 'kubectl', 'helm', 'docker', 'vercel', 'make', 'cargo', 'go', 'mvn',
    'gradle', 'dotnet', 'pytest', 'ruff', 'tsc', 'vite', 'base64', 'ps', 'kill', 'tar', 'unzip',
    'zip', 'gh', 'aws', 'gcloud', 'az', 'brew', 'apt', 'apt-get', 'choco', 'winget', 'make',
    'env', 'timeout', 'sudo', 'xargs', 'nohup', 'base64', 'busybox', 'stdbuf'))
_VERBS = {
    'git': frozenset(('status', 'log', 'diff', 'show', 'rev-parse', 'ls-files', 'branch',
                      'remote', 'fetch', 'pull', 'clone', 'ls-remote', 'push', 'commit', 'add',
                      'checkout', 'switch', 'restore', 'stash', 'merge', 'rebase',
                      'cherry-pick', 'reset', 'clean', 'tag')),
    'npm': frozenset(('install', 'i', 'add', 'publish', 'run', 'test', 'ci', 'exec')),
    'yarn': frozenset(('install', 'add', 'publish')),
    'pip': frozenset(('install',)), 'pip3': frozenset(('install',)),
    'terraform': frozenset(('apply', 'destroy')),
    'kubectl': frozenset(('apply', 'delete')),
    'helm': frozenset(('install', 'uninstall', 'upgrade')),
    'docker': frozenset(('build', 'run', 'push', 'rm')),
    'vercel': frozenset(('deploy',)),
    'gh': frozenset(('pr', 'release', 'issue')),
    'cargo': frozenset(('build', 'test', 'publish', 'install')),
}
def _current(a):
    """What the activity chip shows (P21 D6): the class of the action that decided the
    answer, and a label. Never raw input (slice I)."""
    if a is None:
        return None
    return {'action_class': a.action_class, 'label': _label(a)}


def _label(a):
    """The chip's word for an action: a host from a clear URL, else a tool and a verb from
    the lists above, else a fixed phrase. An argument is never named (I-F4)."""
    if a.chip_host:
        return a.chip_host
    if a.argv is None:                       # a harness tool (Read, Write, WebSearch ...)
        if a.action_class in ('read', 'write_repo'):
            return 'a file outside the workspace' if re.match(r'([/\\]|[A-Za-z]:)', a.target or '') \
                else 'a file in the workspace'
        if a.action_class == 'web':
            return 'search' if a.target == 'search' else ''
        return 'a tool'
    if a.target in ('shell', 'command'):      # the canonicaliser's fixed words
        return a.target
    name = re.split(r'[\\/]', a.argv[0])[-1].lower()
    name = _SHIM.sub('', name)
    if name not in _TOOLS:
        return 'a program'
    verb = a.argv[1].lower() if len(a.argv) > 1 else ''
    return name + ' ' + verb if verb in _VERBS.get(name, ()) else name


def _hook_answer(tx, actor, e, seq, decision, reason, action=None, **mark):
    """Only a request past the token check passes *action*: a foreign one is not
    this execution's, so it never becomes its current action."""
    from . import resources
    fields = {'hook_seq': seq} if seq is not None and seq > e.hook_seq else {}
    if action is not None:
        fields['current_action'] = dict(action, decision=decision, seq=seq)
    if fields:
        tx.update(entities.Execution, e.id, fields, actor=actor)
    _event(tx, 'execution.hook', e, actor, {'seq': seq, 'decision': decision, **mark,
                                            'reason': resources.cut_bound(tx, reason, 500)})
    return {'decision': decision, 'reason': reason, 'execution_id': e.id}


# ── accounts at run time (§12.3, §12.4) ─────────────────────────────────────

LIMIT_DEFAULT_S = 3600
BEAT_S = 60
STORM, STORM_WINDOW_S, PERSIST, COOLDOWN_S = 5, 600, 2, 300


def _iso(epoch):
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(epoch))


def _epoch(iso):
    """Through `instants.instant`: a naive stamp is UTC, not the machine's clock (T-3346)."""
    at = instants.instant(iso)
    if at is None:
        raise ValueError('execution stamp is not a time: %r' % (iso,))
    return at.timestamp()


def limit_until(resets_at, now):
    """The text a limit is stored with: the provider's reset as the router reads it
    (`instants.instant`: a naive value is UTC), written with its offset. A reset that is not
    a time, or already past, holds the default window: released on the next tick it
    would be refused again, uncharged, on every pass (T-106 r6)."""
    at = instants.instant(resets_at)
    if at is None or at.timestamp() <= now:
        return _iso(now + LIMIT_DEFAULT_S)
    return at.isoformat(timespec='milliseconds').replace('+00:00', 'Z')


def limit_passed(limited_until, now):
    """Whether a stored limit's reset has come. A row written since r5 carries its
    offset. A row with no offset was written before r5 and is read in local time, as
    it was released before, so r5 releases none of those early (T-106 r6). A value
    that is not a time counts as come: no account is held forever on a value nobody
    can read (T-106 r5)."""
    at = instants.instant(limited_until)
    if at is None:
        return True
    try:
        if not instants.ZONE.search(limited_until):
            at = at.replace(tzinfo=None).astimezone()  # no offset: local time, as before r5
        return at.timestamp() <= now
    except (OverflowError, OSError, ValueError):
        return True


def account_limited(tx, *, actor, account_id, resets_at=None, now=None):
    """A provider refused for a limit: the account is LIMITED until it resets."""
    a = lifecycle.load(tx, entities.Account, account_id).entity
    now = time.time() if now is None else now
    until = limit_until(resets_at, now)
    if a.health in ('AVAILABLE', 'CONSTRAINED'):
        lifecycle.fire(tx, entities.Account, a.id, 'window_exhausted', actor=actor,
                       reason='the provider refused for a limit; resets %s' % until,
                       fields={'limited_until': until})
    return {'account_id': a.id, 'limited_until': until}


def _held_accounts(unreadable):
    """The accounts that unreadable execution rows belong to, by the account_id in each
    row's body (account_id is not a column). None when a body is not JSON: its account is
    unknown, so every account is held this pass (fyq1523). A malformed account_id (not a
    string) holds every account too. A null or '' account_id names no account: the row holds
    nothing (T-2772 F3; a harness-only row stores null, and holding all for it would stop
    every account for as long as the row stays in the window)."""
    held = set()
    for rec in unreadable:
        try:
            account = json.loads(rec['body']).get('account_id')
        except (ValueError, TypeError, AttributeError, RecursionError):
            return None
        if not isinstance(account, (str, type(None))):
            return None                 # a malformed account_id names no account: hold them all
        if account:                     # None and '' name no account
            held.add(account)
    return held


def accounts_tick(tx, *, actor, now=None):
    """Time-driven account moves: LIMITED past its reset -> AVAILABLE; the
    breaker (per registered account, resource/auth failures only). An account with an
    unreadable execution row is not eligible this pass (fyq1523); the rest go on."""
    now = time.time() if now is None else now
    moved = []
    unreadable = []
    ended = [r.entity for r in tx.listed(entities.Execution, unreadable=unreadable)
             if r.entity.state in ('ENDED_ERROR', 'ENDED_OK') and r.entity.ended_at
             and instants.instant(r.entity.ended_at) is not None]
    if unreadable:                  # Q318: only rows inside the newest executions hold accounts
        inside = set(tx.newest_ids(entities.Execution, NEWEST_ROWS))
        unreadable = [rec for rec in unreadable if rec['id'] in inside]
    held = _held_accounts(unreadable)
    if unreadable:
        log.warning('accounts held this pass by execution rows that will not decode (inside the '
                    'newest %d executions): %s; accounts %s', NEWEST_ROWS,
                    ', '.join(rec['id'] for rec in unreadable),
                    'all' if held is None else ', '.join(sorted(held)) or 'none')
    # fyq1582: a listing skips an Account row that will not decode (logged by id), and a
    # stamp that is not a time skips only its own account; the rest of the tick goes on
    for r in tx.listed(entities.Account):
        a = r.entity
        try:
            since = _epoch(r.updated_at)
        except ValueError as err:
            log.warning('skipped account %s this pass: %s', a.id, err)
            continue
        if held is None or a.id in held:
            continue
        if a.health == 'LIMITED' and a.limited_until and limit_passed(a.limited_until, now):
            lifecycle.fire(tx, entities.Account, a.id, 'reset_time_passed', actor=actor,
                           reason='the limit reset at %s' % a.limited_until,
                           fields={'limited_until': None})
            moved.append((a.id, 'AVAILABLE'))
            continue
        errs = [_epoch(x.ended_at) for x in ended
                if x.account_id == a.id and x.state == 'ENDED_ERROR'
                and x.failure in ('resource', 'auth')]
        oks = [_epoch(x.ended_at) for x in ended
               if x.account_id == a.id and x.state == 'ENDED_OK']
        recent = [t for t in errs if t > now - STORM_WINDOW_S]
        beat = now - since >= BEAT_S
        if a.health in ('AVAILABLE', 'CONSTRAINED') and len(recent) >= STORM:
            trig, to = 'error_storm', 'DEGRADED'
        elif a.health == 'DEGRADED' and beat and len([t for t in errs if t > since]) >= PERSIST:
            trig, to = 'errors_persist', 'OPEN'
        elif a.health == 'DEGRADED' and beat and any(t > since for t in oks):
            trig, to = 'probe_ok', 'AVAILABLE'
        elif a.health == 'OPEN' and now - since >= COOLDOWN_S:
            trig, to = 'cooldown_elapsed', 'DEGRADED'
        else:
            continue
        reason = ('breaker: %d resource errors in %d s' % (len(recent), STORM_WINDOW_S)
                  if trig == 'error_storm' else 'breaker: %s' % trig)
        lifecycle.fire(tx, entities.Account, a.id, trig, actor=actor, reason=reason)
        moved.append((a.id, to))
    return {'moved': moved}


def resume_checked(tx, *, actor, policy, missions, router, execution_id, now):
    """Everything a resume needs (§14) in one transaction: the binding, P9's
    dispatch coverage for this task NOW, P10 choosing the same harness and
    account again. Any failure discards the execution (uncharged) so the task is
    dispatched and judged from scratch. Returns {'ok'} or {'refused': why}."""
    e = lifecycle.load(tx, entities.Execution, execution_id).entity
    m = lifecycle.load(tx, entities.Mission, e.mission_id).entity
    why = binding(tx.conn, e)
    if why is None and e.state == 'AWAITING_APPROVAL' and not _granted(_approval(tx.conn, e),
                                                                       _now_iso()):
        why = 'its approval is no longer granted'
    if why is None:
        plan = lifecycle.load(tx, entities.Plan, e.plan_id).entity
        t = lifecycle.load(tx, entities.Task, e.task_id).entity
        from .work import PolicyDenied
        try:
            auth = authorization.check_dispatch(tx, actor=actor, policy=policy,
                                                missions=missions, mission=m, plan=plan, task=t)
        except PolicyDenied as denied:
            auth = {'outcome': 'denied (%s)' % denied}
        if auth['outcome'] != 'covered':
            why = 'its authorisation no longer covers it (%s)' % auth['outcome']
        else:
            tx.update(entities.Execution, e.id,
                      {'policy_decision_id': auth['policy_decision_id']}, actor=actor)
            rd = router.route(Ref('task', t.id), now, tx=tx, actor=actor, authorization=auth,
                              mission=m, plan=plan, task=t)
            if (rd.result not in ('selected', 'fallback')
                    or (rd.harness_id, rd.account_id) != (e.harness_id, e.account_id)):
                why = 'the resource router no longer chooses %s' % (e.account_id or e.harness_id)
    if why is not None:
        return dict(refuse(tx, actor=actor, execution_id=e.id, reason='cannot resume: ' + why,
                           stop_reason='binding'), refused=why)
    return {'ok': True, 'refused': None}


def adopted(tx, *, actor, execution_id, pid, offset):
    """A restarted Core took over a live process (§15.3)."""
    e = lifecycle.load(tx, entities.Execution, execution_id).entity
    if e.state == 'LOST':
        e = _fire(tx, e.id, 'adopted', actor, 'the process is alive (pid %d)' % pid)
    elif e.state in states.terminal('execution'):
        raise lifecycle.IllegalTrigger('execution', e.state, 'adopted',
                                       'the execution has already ended')
    _event(tx, 'execution.adopted', e, actor, {'pid': pid, 'process_seq': e.process_seq,
                                               'offset': offset})
    return {'execution_id': e.id, 'state': e.state}


class Executions:
    """The execution commands a transport calls, bound to the Missions they
    move (as P9's `Authorization` is): a keyed command's arguments are hashed,
    so no service object travels in them."""

    def __init__(self, *, missions):
        self.missions = missions

    def stop_execution(self, tx, **kw):
        return stop_execution(tx, missions=self.missions, **kw)

    def stop_mission(self, tx, **kw):
        return stop_mission(tx, missions=self.missions, **kw)

    def estop(self, tx, **kw):
        return estop(tx, missions=self.missions, **kw)

    waive_handback = staticmethod(waive_handback)

    rearm = staticmethod(rearm)


# ── reads ───────────────────────────────────────────────────────────────────

def view(conn, execution_id, homes=None):
    row = rows.get(conn, entities.Execution, execution_id)
    if row is None:
        raise lifecycle.NotFound(execution_id)
    from ..execution import pressure
    from .queries import view as v
    out = v(row)
    out.pop('hook_token_hash', None)
    out.pop('broker_token_hash', None)
    if homes is not None:      # the guard is load-bearing: the raw-without-homes read is
        # the pinned contract (test_t144_cut_and_consumption.py:233) and `scrub_text` has
        # no registry to project with when homes is None (T-9601 F3 owns that default)
        out = system_value(out, homes, path_keys=PATH_KEYS, authored=())
    out['context'] = pressure.view(row.entity)
    from .live import explain, handoff_of
    out['handoff'] = handoff_of(conn, row.entity, homes)
    out['why'] = explain(conn, row.entity, homes)
    out['inventory'] = inventory(row.entity.inventory_sha256)
    out['artifacts'] = artifacts_of(conn, row.entity)
    _project_harness_text(conn, out, homes)
    return out


def record_artifact(tx, *, actor, execution, sha, media_type, size, kind, label=''):
    """*execution* produced the artifact *sha* (ADR-0034 §1, P21 D5): its Artifact
    row when the bytes are new, its producer record, and `artifact.recorded`."""
    if tx.get(entities.Artifact, sha) is None:
        tx.insert(entities.Artifact(id=sha, media_type=media_type, size=size), actor=actor)
    rec = entities.ArtifactRecord(id=ids.new_id('artifact_record'), artifact_id=sha,
                                  produced_by=Ref('execution', execution.id), kind=kind,
                                  task_id=execution.task_id, mission_id=execution.mission_id,
                                  label=label)
    tx.insert(rec, actor=actor)
    m = lifecycle.load(tx, entities.Mission, execution.mission_id).entity
    tx.append(new_event('artifact.recorded', Ref('artifact_record', rec.id), actor, payload={
        'artifact_id': sha, 'kind': kind, 'execution': execution.id,
        'task_id': execution.task_id}, workspace=m.workspace_id, project=m.project_id))
    return rec


def artifacts_of(conn, e):
    """What *e* produced, oldest first: {artifact_id, kind, label}."""
    return [{'artifact_id': r.entity.artifact_id, 'kind': r.entity.kind,
             'label': r.entity.label}
            for r in rows.where(conn, entities.ArtifactRecord, task_id=e.task_id)
            if r.entity.produced_by.id == e.id]


def inventory(sha):
    """The recorded inventory of what an execution's settings sources load
    (ADR-0049), read from its artifact; None when none was recorded, and an
    `unavailable` note — never a guess — when the artifact cannot be read."""
    if sha is None:
        return None
    import json
    from ...infra.artifacts import store

    def no_dupes(pairs):
        # a repeated key is last-wins in json.loads: the shown record would not be the first value stored
        if len({k for k, _ in pairs}) != len(pairs):
            raise ValueError('a duplicate JSON key')
        return dict(pairs)
    try:
        got = json.loads(store.get(sha).decode('utf-8'), object_pairs_hook=no_dupes)
    except (OSError, ValueError) as e:
        return {'unavailable': 'the inventory %s cannot be read: %s' % (sha, type(e).__name__)}
    return got if isinstance(got, dict) else {'unavailable': 'the inventory is not an object'}


def entity(conn, execution_id):
    """The Execution entity itself (what a read of its output needs)."""
    row = rows.get(conn, entities.Execution, execution_id)
    if row is None:
        raise lifecycle.NotFound(execution_id)
    return row.entity


def checkpoints(conn, execution_id, homes=None):
    """The checkpoints of an execution (p12-design-gate §19): at most one. What the
    task and mission authored is as written; the rest (hook reasons, the agent's
    last error) is system text and is projected."""
    if rows.get(conn, entities.Execution, execution_id) is None:
        raise lifecycle.NotFound(execution_id)
    got = rows.where(conn, entities.Checkpoint, execution_id=execution_id)
    if not got:
        return []
    homes = _homes(conn, homes)
    return [system_value(r.entity.to_dict(), homes,
                         authored=(('objective',), ('constraints',), ('success_criteria',)))
            for r in got]


def of_task(conn, task_id, homes=None):
    from .queries import view as v
    if rows.get(conn, entities.Task, task_id) is None:
        raise lifecycle.NotFound(task_id)
    out = []
    from ..execution import pressure
    for r in rows.where(conn, entities.Execution, task_id=task_id):
        d = v(r)
        d.pop('hook_token_hash', None)
        d.pop('broker_token_hash', None)
        d['context'] = pressure.view(r.entity)
        _project_harness_text(conn, d, homes)
        out.append(d)
    return out


def _project_harness_text(conn, d, homes):
    """The harness's own words of an execution (summary, workdir, adapter_state) with the
    read homes scrubbed: the row stays raw, the read projects it (T-144)."""
    fields = [k for k in ('summary', 'workdir', 'adapter_state') if d.get(k)]
    if fields:
        h = _homes(conn, homes)
        for k in fields:
            d[k] = system_value(d[k], h)
