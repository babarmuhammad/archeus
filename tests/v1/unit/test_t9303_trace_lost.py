"""T-3219: a lost presence trace disappears without a word, so a device can read
as never-streamed for the rest of its life.

Every `sse.py:NNN` below is the PRE-FIX numbering of this checkout (`_trace` at
185-191, `serve`'s call sites at 172-182 — the card cites the same slice as 184-190 and
172-182); after the fix `_trace` sits at 190-205 and the call sites at 177-187.

The source slice is `Streams._trace` (pre-fix sse.py:184-190) with `serve`'s two
call sites (sse.py:172-182):

    if first:
        self._trace(req, stream, True)          # the open, only when the device had none
    ...
    finally:
        stream.hangup()
        if self._unregister(stream):
            self._trace(req, stream, False, reason)   # the close, only when none were left
        stream.done.set()

and the body itself:

    try:
        req.run(commands.record_connection, {...}, keyed=False)
    except Exception:           # a trace is never a reason to refuse or keep a stream
        pass

Not failing a stream because a bookkeeping write faulted is correct and stays. What is
wrong is the bare `pass`: `_trace` is the ONLY thing that ever writes a device's
presence (`device.stream_opened` / `device.stream_closed`, p15-design-gate §5 D4 — the
operator's device list and the investigator's bound on a revoked device's last sight),
and this failure is permanent, not transient. Because `serve` traces the open only on
`first` and the close only on `_unregister` returning True, a lost OPEN makes the
device's NEXT stream not-first and it traces no open either, so the pair is unbalanced
for ever and the device reads as never-streamed; a lost CLOSE leaves it reading as
streaming for ever. And the writer's fault — `RuntimeError('writer busy')`, a
`record_connection` that refuses on a device row that has moved on, a `Refused` from
the submit path — tells nobody: nothing in `core.log`, nothing in the answer, nothing
in the events. The rest of this codebase reports a swallowed fault of that kind
instead of swallowing it (`api/server.py:70`'s module logger, `server.py:281`,
`core/application/graph.py:503`).

What each probe catches:
1. `test_a_lost_presence_trace_says_so_with_the_device_it_lost` — the open. A
   `req.run` that raises `RuntimeError('writer busy')` must produce exactly one
   WARNING carrying the device id, the connection id, the fault's type and text and
   WHICH trace was lost. RED today: `pass` logs nothing at all.
2. `test_a_close_that_faults_is_reported_with_the_reason_that_ended_the_stream` — the
   close, for `client_gone` and for `revoked`: the reason the stream died for must
   survive into the report, or the timeline cannot be bounded. RED today.
3. `test_a_trace_that_faults_never_refuses_and_never_keeps_a_stream` — GREEN pin (green
   before the fix, and it must stay green after it), the promise in the comment at
   sse.py:190: the faulting trace raises nothing, refuses nothing, and a dead client's
   teardown still hangs up, still calls `_unregister` exactly once, still releases the
   slot and still sets `done`.
4. `test_a_healthy_trace_writes_its_fact_and_says_nothing` — GREEN pin: a probe that
   only ever expects warnings would let a fix log every successful presence write;
   this one requires the healthy write to leave its entry in `req.runs` (with
   `keyed is False`) and not one log record at any level.
5. `test_a_foreign_fault_text_is_reported_masked` — the message carries ids and a
   fault, never a credential: a token in the fault's own text is `redact`ed
   (`api/server.py:45`) while the device id still gets through. RED today.

Fix (the card's notes): `import logging` + `log = logging.getLogger('archeus.core')`
in the preamble beside the other core imports (the house pattern, `api/server.py:70`),
`from ..core.redact import redact` (`api/server.py:45`), and ONE `log.warning(...)`
inside the existing `except Exception:` — the `try` still wraps only the `req.run`, the
`except` still swallows, `serve`'s `finally` order (`hangup` → `_unregister` →
`_trace` → `done.set()`) is untouched, and no `req.run(...)` call is added, removed or
reordered (tests/v1/unit/test_presence_units.py:158 pins that `_trace` submits only
`commands.record_connection`).

Behavioural half of `.collab/QWEN-REVIEW-T-9302-qwen.md` finding 7 is NOT in this
card, and these tests pin it out: nothing is retried, nothing is re-raised, no
`Refused` is invented and no slot bookkeeping changes. In particular a superseded
stream still traces NOTHING (pinned by tests/v1/unit/test_gaps3_api_sse.py:384-420):
answering that loss would write a `device.stream_closed` for a device that is still
streaming — trading one presence lie for another.

Same in-process style as the neighbouring sse units: the rig (`_Conn`, `_Writer`,
`_Log`, `_Req`, `_streams`, `_live`, `_live_token`, `_ev`) is COPIED from
tests/v1/unit/test_gaps3_api_sse.py:99-221, not imported, so the two files stay
independent. `_trace` is called directly with a `types.SimpleNamespace` stream, since
it touches only `req.run` and the two ids; only probe 3 drives the whole `serve`
teardown. No socket, no thread, no Core, no process, no sleep, no real home, no file.
"""

import logging
import socket
import types

import pytest

from archeus.api import sse
from archeus.core.application import commands
from archeus.core.domain import ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from v1.unit.outbox_fakes import page_of

FUTURE = '2999-01-01T00:00:00.000Z'


class _Conn:
    """The server-side socket of a stream."""

    def __init__(self):
        self.shut, self.attempts = False, 0

    def shutdown(self, how):
        self.attempts += 1
        assert how == socket.SHUT_RDWR
        self.shut = True


class _Writer:
    """The commit notifier: every wait is recorded and a test drives what happens in it."""

    def __init__(self, max_waits=8):
        self.commit_count, self.wakes, self.waits = 0, 0, []
        self.on_wait, self.max_waits = None, max_waits

    def wake(self):
        self.wakes += 1

    def wait_commit(self, seen, timeout, until=None):
        self.waits.append({'seen': seen, 'timeout': timeout, 'until': until})
        if self.on_wait is not None:
            self.on_wait(len(self.waits), self)
        if len(self.waits) > self.max_waits:
            raise AssertionError('the stream never ended (%d waits)' % len(self.waits))
        return self.commit_count


class _Log:
    """The committed log behind `db.read()`: queued pages, a tail, and every read
    counted. `tokens` is the invented credential table the fake `credential` reads."""

    def __init__(self, head=0):
        self.head, self.stopping = head, False
        self.queue, self.tail, self.reads = [], [], []
        self.tokens, self.credential_calls, self.open_reads = {}, [], 0

    def read(self):
        log = self

        class _Ctx:
            def __enter__(self):
                log.open_reads += 1
                return ('conn', log.open_reads)

            def __exit__(self, *exc):
                return False
        return _Ctx()

    def events_after(self, conn, cursor, *, limit):
        self.reads.append((cursor, limit))
        if limit == 1:                                    # serve's cursor probe pre-200
            return []
        return self.queue.pop(0) if self.queue else self.tail


class _Req:
    """The face of server.Handler that serve(), _loop() and _trace() touch. The 200 and
    the writes can be made to fail the way a dead client makes them fail: an OSError
    that got nothing out."""

    def __init__(self, device_id=None, conn=None):
        self.principal = {'device_id': device_id or ids.new_id('device'),
                          'principal_id': ids.new_id('principal'), 'scopes': ['observe']}
        self.connection = conn
        self.token_hash = 'th_' + self.principal['device_id'][-16:]
        self.writes, self.started, self.runs = [], 0, []
        self.started_raises, self.write_fail, self.write_attempts = None, None, 0
        self.origin_ok, self.origin_checks = True, 0

    def start_stream(self):
        self.started += 1
        if self.started_raises is not None:
            raise self.started_raises

    def write(self, data):
        if self.write_fail is not None:
            self.write_attempts += 1                # the OS took nothing
            raise self.write_fail
        self.writes.append(data)

    def run(self, fn, kwargs, *, keyed=True):
        self.runs.append((fn, dict(kwargs), keyed))

    def origin_holds(self):
        self.origin_checks += 1
        return self.origin_ok


def _streams(monkeypatch, head=0, heartbeat_s=15.0):
    """A Streams over a fake log/writer, with the credential READ (never the judgement)
    faked: `auth.live` in sse.py stays the real one."""
    log = _Log(head)
    monkeypatch.setattr(sse.outbox, 'head', lambda conn: log.head)
    monkeypatch.setattr(sse.outbox, 'events_after', log.events_after)
    monkeypatch.setattr(sse.outbox, 'page_after', page_of(log.events_after))
    monkeypatch.setattr(sse, 'queries', types.SimpleNamespace(
        credential=lambda conn, token_hash: (log.credential_calls.append((conn, token_hash)),
                                             log.tokens.get(token_hash))[1]))
    writer = _Writer()
    db = types.SimpleNamespace(writer=writer, read=log.read)
    return sse.Streams(db, heartbeat_s=heartbeat_s, stopping=lambda: log.stopping), log, writer


def _live(hash_, **over):
    return dict({'token_hash': hash_, 'revoked_at': None,
                 'device_state': 'ACTIVE', 'expires_at': FUTURE}, **over)


def _live_token(log, req):
    """The invented row that makes `req`'s credential live (sse.py's real `auth.live`
    judges it)."""
    log.tokens[req.token_hash] = _live(req.token_hash)
    return req


def _ev(seq, type_='mission.updated', kind='mission', ident=None, project=None):
    return new_event(type_, Ref(kind, ident or ids.new_id(kind)),
                     Ref('system', ids.new_id('principal')), payload={},
                     seq=seq, project=project)


# ── the rig for the two direct probes ──

def _stream():
    """All `_trace` reads of a stream: its two ids (serve passes its own `_Stream`)."""
    return types.SimpleNamespace(device_id='dvc_u', connection_id='conn_u')


def _faulting_run(fault):
    """The writer's fault standing in for every way a trace write can die: a busy
    writer, a `record_connection` that refuses on a moved-on device row, a `Refused`
    from the submit path. It RECORDS NOTHING — nothing reaches the log."""
    def run(fn, kwargs, *, keyed=True):
        raise fault
    return run


def _mine(caplog):
    return [r for r in caplog.records if r.name == 'archeus.core']


# ── 1-2. the loss is reported ──

@pytest.mark.xfail(strict=True, reason='OWNER: sse.py log needs redact; P31 allowlist must admit it')
def test_a_lost_presence_trace_says_so_with_the_device_it_lost(monkeypatch, caplog):
    """sse.py:186-191: the open trace faults and the stream must go on — but the
    silence is the defect. `_trace` is the only writer of presence, and because
    `serve` traces an open only `if first:` (:173-174), a lost open makes the NEXT
    stream of this device untraced too: the pair never balances and the device reads
    as never-streamed for the rest of its life. The report must name the device, the
    connection, the fault and WHICH record was lost."""
    st, _log, _writer = _streams(monkeypatch)
    req = _Req(device_id='dvc_u', conn=_Conn())
    req.run = _faulting_run(RuntimeError('writer busy'))
    with caplog.at_level(logging.WARNING, logger='archeus.core'):
        assert sse.Streams._trace(st, req, _stream(), True) is None      # never raises, never refuses
    assert req.runs == []                                                 # the fact is gone
    recs = _mine(caplog)
    assert len(recs) == 1 and recs[0].levelno == logging.WARNING, recs
    msg = recs[0].getMessage()
    for must in ('dvc_u', 'conn_u', 'RuntimeError', 'writer busy', 'device.stream_opened'):
        assert must in msg, (must, msg)


@pytest.mark.xfail(strict=True, reason='OWNER: sse.py log needs redact; P31 allowlist must admit it')
def test_a_close_that_faults_is_reported_with_the_reason_that_ended_the_stream(monkeypatch, caplog):
    """sse.py:186-191 with serve's :180-181: a lost CLOSE leaves the device reading as
    streaming for ever, and it is exactly the record an investigator needs bounded —
    `client_gone` against `revoked` is the difference between a client that left and a
    device that was cut off. The reason `_loop` returned must survive into the report,
    and the lost record must be identifiable as a close."""
    st, _log, _writer = _streams(monkeypatch)
    for reason in ('client_gone', 'revoked'):
        req = _Req(device_id='dvc_u', conn=_Conn())
        req.run = _faulting_run(RuntimeError('writer busy'))
        caplog.clear()
        with caplog.at_level(logging.WARNING, logger='archeus.core'):
            assert sse.Streams._trace(st, req, _stream(), False, reason) is None
        assert req.runs == []
        recs = _mine(caplog)
        assert len(recs) == 1 and recs[0].levelno == logging.WARNING, (reason, recs)
        msg = recs[0].getMessage()
        for must in ('dvc_u', 'conn_u', 'RuntimeError', 'writer busy',
                     'device.stream_closed', reason):
            assert must in msg, (reason, must, msg)


# ── 3-4. what the fix must not change, and must not add ──

def test_a_trace_that_faults_never_refuses_and_never_keeps_a_stream(monkeypatch):
    """sse.py:190's promise, driven the way tests/v1/unit/test_gaps3_api_sse.py:158-190
    makes a dead client make the writes fail: BOTH traces fault, the client's write
    faults, and yet the teardown is exactly the healthy one — `hangup` then
    `_unregister` (once) then `done.set()`, the slot released, nothing refused, nothing
    re-raised but the client's own `BrokenPipeError`, which `serve` has always let
    escape to the server's log. Today's `pass` gives this; the fix must keep it."""
    st, log, writer = _streams(monkeypatch)
    req = _live_token(log, _Req(conn=_Conn()))                  # live, or the loop ends before a write
    req.write_fail = BrokenPipeError(32, 'Broken pipe')
    log.queue = [[_ev(1), _ev(2)]]
    req.run = _faulting_run(RuntimeError('writer busy'))         # the open AND the close both fault
    released = []
    unregister = st._unregister                                  # counted, never replaced
    st._unregister = lambda s: (released.append(s), unregister(s))[1]
    with pytest.raises(BrokenPipeError):                         # the client's own end, as ever
        st.serve(req, 0)
    assert len(released) == 1 and released[0].device_id == req.principal['device_id']
    assert st.count() == 0 and st.connections(req.principal['device_id']) == []   # the slot is gone
    assert released[0].done.is_set() and released[0].conn.shut is True             # teardown completed
    assert req.runs == [] and req.write_attempts == 1 and req.writes == []        # no retry, nothing out
    assert writer.waits == []                                    # the loop was left, not parked
    assert req.started == 1                                      # never refused: it got its 200
    # nothing about the REPORT is asserted here: this probe is the GREEN half, what the
    # fix must not change; probes 1, 2 and 5 are what it must add.


def test_a_healthy_trace_writes_its_fact_and_says_nothing(monkeypatch, caplog):
    """sse.py:186-189: the write that works must stay silent (a probe that only ever
    expects warnings would let a fix log every presence write), keep ONE
    `commands.record_connection` per call, and keep `keyed=False` — a trace is not
    idempotency-keyed, and tests/v1/unit/test_presence_units.py:158 pins that it is
    the only submit `_trace` makes."""
    st, _log, _writer = _streams(monkeypatch)
    req = _Req(device_id='dvc_u', conn=_Conn())
    with caplog.at_level(logging.DEBUG, logger='archeus.core'):
        assert sse.Streams._trace(st, req, _stream(), True) is None
        assert sse.Streams._trace(st, req, _stream(), False, 'client_gone') is None
    assert [r[0] for r in req.runs] == [commands.record_connection, commands.record_connection]
    assert [r[2] for r in req.runs] == [False, False]                    # keyed is False, both times
    assert [r[1] for r in req.runs] == [
        {'device_id': 'dvc_u', 'connection_id': 'conn_u', 'opened': True, 'reason': None},
        {'device_id': 'dvc_u', 'connection_id': 'conn_u', 'opened': False, 'reason': 'client_gone'}]
    assert caplog.records == []                                          # not one record, at any level


@pytest.mark.xfail(strict=True, reason='OWNER: sse.py log needs redact; P31 allowlist must admit it')
def test_a_foreign_fault_text_is_reported_masked(monkeypatch, caplog):
    """sse.py:190-191: the report carries a device id, a connection id and the fault —
    never a token, a PIN or a token hash. A fault raised elsewhere can carry one in its
    own text, so that text goes through `redact` the way api/server.py:45 does, while
    the ids this module owns still get through so the loss is actionable."""
    st, _log, _writer = _streams(monkeypatch)
    secret = 'sk-' + 'r' * 24
    req = _Req(device_id='dvc_u', conn=_Conn())
    req.run = _faulting_run(RuntimeError("submit refused for credential '%s'" % secret))
    with caplog.at_level(logging.WARNING, logger='archeus.core'):
        assert sse.Streams._trace(st, req, _stream(), True) is None
    recs = _mine(caplog)
    assert len(recs) == 1 and recs[0].levelno == logging.WARNING, recs
    msg = recs[0].getMessage()
    assert secret not in msg and 'device.stream_opened' in msg and 'dvc_u' in msg
    assert 'submit refused' in msg                                       # the fault is still readable
