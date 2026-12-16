import time
from types import SimpleNamespace

import pytest

from archeus.core.application import commands, resources
from archeus.core.domain import entities
from archeus.infra.db import rows
from v1.conftest import archeus_home  # noqa: F401
from v1.integration.conftest import db  # noqa: F401
from v1.integration.test_routing import Rig


@pytest.fixture
def r(db):
    return Rig(db)


def _plan(rig, mid):
    with rig.db.read() as c:
        return commands.active_plan(c, mid).entity


def test_a_route_approval_past_its_route_ttl_is_not_an_approved_fallback(r, monkeypatch):
    a = r.account('A', priority=1)
    b = r.account('B', priority=2, fallback='ask')
    r.feed.set(a, '5h', 100)
    r.feed.set(b, '5h', 79)
    mid = r.ready()
    (t,) = r.all(entities.Task, mission_id=mid)
    plan = _plan(r, mid)
    r.dispatch(mid)
    r.decide(r.pending(mid))
    later = time.time() + 25 * 3600
    monkeypatch.setattr(time, 'time', lambda: later)
    with r.db.read() as c:
        assert resources._approved_fallbacks(c, t, plan) == []


def test_an_approved_action_approval_with_no_expiry_grants_nothing():
    from archeus.core.application import executions as X
    now = '2026-09-26T10:00:00Z'
    assert X._granted(SimpleNamespace(state='APPROVED', expires_at=None), now) is False


def test_a_probe_that_raises_refuses_one_resume_and_does_not_escape_the_pass():
    from archeus.core.domain import ids
    from archeus.core.execution.manager import ExecutionManager

    class Probe:
        def discover(self):
            raise RuntimeError('probe exploded')

    m = ExecutionManager.__new__(ExecutionManager)
    calls = []
    m._do = lambda command, **kw: calls.append(command.__name__) or {'refused': False}
    m._adapter = lambda e, handle=None: Probe()
    e = SimpleNamespace(id=ids.new_id('execution'), harness_id='h')
    assert m._resume(e, None) is True
    assert calls == ['refuse']


class _Clock:
    def __init__(self):
        self.t = 1000.0

    def monotonic(self):
        return self.t


class _Toggle:
    def __init__(self):
        self.bad = True
        self.state = 'exited'

    def status(self, handle):
        from archeus.harnesses import base
        return base.ProcStatus(self.state, 0 if self.state == 'exited' else None)

    def collect_result(self, handle):
        if self.bad:
            raise PermissionError(13, 'stream.jsonl is locked')
        return None


def _manager(monkeypatch, adapter):
    from archeus.core.execution import manager as manager_mod
    from archeus.core.execution.manager import ExecutionManager
    from archeus.harnesses import base
    clock = _Clock()
    monkeypatch.setattr(manager_mod, 'time', SimpleNamespace(monotonic=clock.monotonic,
                                                             time=time.time))
    m = ExecutionManager.__new__(ExecutionManager)
    m.lost_after, m.start_timeout = 90.0, 60.0
    m._noted = set()
    m.node = SimpleNamespace(precompacted=lambda eid: False, kill=lambda *a, **k: 'killed')
    e = SimpleNamespace(id='exe_1', state='RUNNING', process_seq=1, isolated=False,
                        usage=None, stream_offset=0, stop_reason=None, account_id=None)
    p = {'adapter': adapter, 'handle': base.ProcessHandle('exe_1', 4242, 7.0, '.'),
         'context': None, 'offset': 0, 'pressure': None, 'seq': 1}
    m._procs = {'exe_1': p}
    m._unconfirmed_since = {}
    m._tail = lambda e, p: False
    m._tail_budget = lambda e, p: False
    m._replay_tools = lambda p: None
    m._hooks = lambda e, p, disarmed: False
    m._control = lambda e, m_, p, disarmed: False
    m._halt = lambda e, p: False
    m._progress = lambda e, p: None
    m._reload = lambda e: e
    m._tombstone = lambda e: None
    m.events = []
    m._do = lambda command, **kw: m.events.append((command.__name__, kw))
    m.clock = clock
    return m, e, p


def test_an_unreadable_stream_that_became_readable_restarts_the_grace(monkeypatch):
    adapter = _Toggle()
    m, e, p = _manager(monkeypatch, adapter)
    collected = []
    m._collect = lambda e, p, st, budget_left=True: (
        collected.append(p.get('no_output')), adapter.collect_result(p['handle']))
    assert m._watch(e, None, False) is True
    m.clock.t += 80
    adapter.bad = False
    assert m._watch(e, None, False) is True
    m.clock.t += 20
    adapter.bad = True
    assert m._watch(e, None, False) is True
    assert True not in collected


def test_an_unreadable_second_collect_past_the_grace_does_not_escape_the_pass(monkeypatch):
    adapter = _Toggle()
    m, e, p = _manager(monkeypatch, adapter)

    def collect(e, p, st, budget_left=True):
        if p.get('no_output'):
            raise OSError(13, 'the exit cannot be recorded')
        adapter.collect_result(p['handle'])
    m._collect = collect
    assert m._watch(e, None, False) is True
    m.clock.t += 90
    assert m._watch(e, None, False) is True


def test_a_starting_process_with_an_unreadable_size_stops_at_start_timeout(monkeypatch):
    adapter = _Toggle()
    adapter.state = 'running'
    m, e, p = _manager(monkeypatch, adapter)
    e.state = 'STARTING'
    p.update(tools_ready=True, size=None)
    m._expire_calls = lambda p, now: None
    m._offset = lambda e: (_ for _ in ()).throw(OSError(13, 'locked'))
    m._watch(e, None, False)
    m.clock.t += 59
    m._watch(e, None, False)
    assert m.events == []
    m.clock.t += 1
    m._watch(e, None, False)
    assert [(n, kw.get('stop_reason')) for n, kw in m.events] == [('stop', 'output_idle')]


def test_a_retry_refused_by_the_emergency_stop_ends_the_call_invalid_and_ledgers_attempt_one(db):
    import os

    from archeus.infra.paths import stop_sentinel
    from v1.unit.test_gaps27_core_app_calls_outcomes_b import (
        Scripted, _actors, _ask, _decisions, _ledgers, _no_json, _own, _permit)

    class StopOnFirst(Scripted):
        def call(self, spec):
            if not self.sent:
                os.makedirs(os.path.dirname(stop_sentinel()), exist_ok=True)
                open(stop_sentinel(), 'w').close()
            return super().call(spec)

    system, user = _actors(db)
    _permit(db, user, 'pi')
    scripted = StopOnFirst('pi', [_no_json({'tokens_in': 20, 'tokens_out': 10})])
    try:
        got = _ask(_own(db, system, [scripted]))
    finally:
        if os.path.exists(stop_sentinel()):
            os.remove(stop_sentinel())
    assert len(scripted.sent) == 1
    assert got.state == 'invalid' and got.attempts == 1
    assert 'the answer carried no JSON' in got.detail and 'emergency stop' in got.detail
    (rd,) = _decisions(db)
    assert rd.outcome['state'] == 'invalid'
    assert [(led.tokens_in, led.tokens_out) for led in _ledgers(db)] == [(20, 10)]


def test_a_decline_after_a_refused_retry_says_why_not_that_it_failed_twice(monkeypatch):
    from archeus.core.application import conversation as conv
    said = []
    monkeypatch.setattr(conv, '_user', lambda tx, mid: SimpleNamespace(id=mid))
    monkeypatch.setattr(conv, '_intent', lambda *a, **k: SimpleNamespace(id='i'))
    monkeypatch.setattr(conv, '_reply', lambda tx, actor, msg, it, text, **k: said.append(text))
    conv.Conversations.decline(None, None, actor=None, message_id='m', route_decision_id='r',
                               state='invalid',
                               detail='the answer carried no JSON; the retry did not run: '
                                      'emergency stop')
    assert 'the retry did not run: emergency stop' in said[0]
    assert 'twice' not in said[0]


def test_a_database_closed_while_checking_the_retry_ends_the_call_and_does_not_escape(db,
                                                                                    monkeypatch):
    from archeus.core import calls as OC
    from v1.unit.test_gaps27_core_app_calls_outcomes_b import (
        Scripted, _actors, _ask, _decisions, _ledgers, _no_json, _own, _permit)
    system, user = _actors(db)
    _permit(db, user, 'pi')
    scripted = Scripted('pi', [_no_json({'tokens_in': 20, 'tokens_out': 10})])
    checks = iter([None, RuntimeError('the database is closed')])

    def refusal(self, adapter):
        got = next(checks)
        if isinstance(got, Exception):
            raise got
        return got
    monkeypatch.setattr(OC.OwnCalls, '_refusal', refusal)
    got = _ask(_own(db, system, [scripted]))
    assert len(scripted.sent) == 1
    assert got.state == 'invalid' and 'the database is closed' in got.detail
    (rd,) = _decisions(db)
    assert rd.outcome['state'] == 'invalid'
    assert [(led.tokens_in, led.tokens_out) for led in _ledgers(db)] == [(20, 10)]


def test_an_error_after_the_response_began_is_not_logged_as_answered_500(caplog):
    from v1.unit.test_gaps26_broker_a import issue, make_broker, request, serve
    b, _ = make_broker()
    token, _ = issue(b)

    def forward(req, bd, d, put, t0):
        put(b'HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n')
        raise RuntimeError('boom after the head was written')
    b._forward = forward
    with caplog.at_level('ERROR'):
        serve(b, request(token))
    assert 'answered 500' not in caplog.text
    assert 'after its response began' in caplog.text


def test_a_failing_failure_log_still_sends_the_local_500_from_the_bridge(monkeypatch):
    from archeus.node import broker_bridge as W

    class Sock:
        def __init__(self):
            self.sent = b''

        def sendall(self, data):
            self.sent += data

        def shutdown(self, how):
            pass

    def boom(err, what):
        raise RuntimeError('the log is down')
    monkeypatch.setattr(W, 'log_failure', boom)
    bridge = W.Bridge.__new__(W.Bridge)

    def serve(sock):
        raise ValueError('bridge bug')
    bridge._serve = serve
    sock = Sock()
    with pytest.raises(RuntimeError):
        bridge.serve(sock)
    assert sock.sent.startswith(b'HTTP/1.1 500')
