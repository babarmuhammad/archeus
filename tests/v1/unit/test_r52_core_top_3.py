"""R52 probes for `archeus/core/calls.py` (OwnCalls.run with fakes: routing outcomes,
retry, the emergency stop, the working directory and the caller's check), the thread
lifecycle of `archeus/core/runtime.py` (EngineLoop and ExecLoop, one pass or one tick
at a time) and the busy test that `Engine.run` uses to wait for a mission's processes
(`engine._busy`).

Every loop is bounded: a step, tick or call counter raises `Runaway` (a BaseException)
past its limit, every thread is joined with a timeout and asserted not alive, and no
fake sleeps for longer than a few milliseconds.
"""

import threading
import time
from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from archeus.core import calls, engine, runtime
from archeus.core.application import calls as C
from archeus.core.application import resources
from archeus.harnesses import base


class Runaway(BaseException):
    """A fake was called past its bound: the code under test is looping."""


# ── engine._busy: a live process keeps the mission waited for ───────────────

def _states(*states):
    return [SimpleNamespace(entity=SimpleNamespace(id='x%d' % i, state=s))
            for i, s in enumerate(states)]


class _Read:
    def __enter__(self):
        return object()

    def __exit__(self, *_):
        return False


def _busy_with(monkeypatch, states_):
    monkeypatch.setattr(engine.rows, 'where', lambda conn, cls, **eq: states_)
    eng = object.__new__(engine.Engine)
    eng.db = SimpleNamespace(read=lambda: _Read())
    return eng._busy('msn_x')


@pytest.mark.parametrize('state', ['INTENT', 'STARTING', 'RUNNING', 'PAUSING', 'STOPPING',
                                   'HANDING_OFF'])
def test_a_mission_with_a_live_process_is_busy(monkeypatch, state):
    assert _busy_with(monkeypatch, _states(state)) is True


@pytest.mark.parametrize('state', ['AWAITING_APPROVAL', 'PAUSED', 'LOST', 'ENDED_OK'])
def test_a_mission_with_no_running_process_is_not_busy(monkeypatch, state):
    assert _busy_with(monkeypatch, _states(state)) is False


def test_a_mission_whose_only_execution_is_handing_off_is_busy_and_run_waits(monkeypatch):
    # the hand-off process is alive: run() must not return while it is
    monkeypatch.setattr(engine.rows, 'where', lambda conn, cls, **eq: _states('HANDING_OFF'))
    eng = object.__new__(engine.Engine)
    eng.db = SimpleNamespace(read=lambda: _Read())
    eng.poll = 0.001
    polls = [0]

    def step(_mid):
        return {'changed': False, 'did': None, 'state': 'EXECUTING', 'stop': 'waiting'}

    def busy(mid):
        polls[0] += 1
        if polls[0] > 50:
            raise Runaway('busy polled %d times' % polls[0])
        return engine.Engine._busy(eng, mid)

    eng.step, eng.manager = step, SimpleNamespace(tick=lambda: False)
    eng._busy = busy
    with pytest.raises(RuntimeError, match='ran past'):
        eng.run('msn_x', timeout=0.02)
    assert polls[0] >= 1


# ── calls.OwnCalls: one call with fakes ─────────────────────────────────────

class _CallWriter:
    def __init__(self, route):
        self.route, self.ends = route, []

    def execute(self, command, kwargs):
        if command is resources.record_call_route:
            return self.route
        if command is C.end_call:
            self.ends.append(kwargs)
        return None


class _CallDb:
    def __init__(self, route):
        self.writer = _CallWriter(route)

    def read(self):
        return nullcontext(None)


class _Adapter:
    id = 'h'

    def __init__(self, results=()):
        self.results, self.calls = list(results), 0

    def call(self, spec):
        self.calls += 1
        if self.calls > 5:
            raise Runaway('adapter called %d times' % self.calls)
        got = self.results.pop(0)
        if isinstance(got, BaseException):
            raise got
        return got


def _route(result='selected', candidates=()):
    decision = {'result': result, 'harness_id': 'h', 'account_id': 'acc_1',
                'account_ref': None, 'model': 'm', 'candidates': list(candidates)}
    snap = {'accounts': [{'harness': 'h', 'id': 'acc_1', 'ref': None, 'home_ref': None}]}
    return {'route_decision_id': 'rte_1', 'decision': decision, 'snapshot': snap}


@pytest.fixture
def world(monkeypatch, tmp_path):
    monkeypatch.setattr(resources, 'call_snapshot',
                        lambda conn, **kw: ({}, {'accounts': [
                            {'harness': 'h', 'id': 'acc_1', 'ref': None, 'home_ref': None}]},
                            None))
    monkeypatch.setattr(C, 'terms', lambda conn: {'h': SimpleNamespace(headless='permitted')})
    stop = tmp_path / 'STOP'
    monkeypatch.setattr(calls, 'stop_sentinel', lambda: str(stop))
    return SimpleNamespace(stop=stop, tmp=tmp_path)


def _oc(db, adapter):
    return calls.OwnCalls(db, actor='prn_x', callers=[adapter],
                          preference=SimpleNamespace(get=lambda: None))


def _run(oc, check=lambda p: [], workdir=None):
    return oc.run(purpose='knowledge_extraction', source={}, workspace_id='ws_global',
                  project_id=None, prompt='p', schema=None, check=check, workdir=workdir)


def test_an_own_call_timeout_must_be_a_finite_positive_number():
    db = _CallDb(_route())
    for bad in (0, -1, True, float('inf'), float('nan'), '5'):
        with pytest.raises(ValueError):
            calls.OwnCalls(db, actor='a', callers=[], preference=None, timeout_s=bad)
    assert calls.OwnCalls(db, actor='a', callers=[], preference=None, timeout_s=5).timeout_s == 5


def test_a_call_with_no_route_ends_unavailable_with_the_reason_and_runs_nothing(world):
    cand = [{'eliminated_at_step': 'health', 'reason': 'the harness is down'}]
    db, adapter = _CallDb(_route('blocked', cand)), _Adapter()
    got = _run(_oc(db, adapter), workdir=str(world.tmp))
    assert (got.state, got.detail, adapter.calls) == ('unavailable', 'the harness is down', 0)
    assert db.writer.ends[-1]['outcome'] == {'state': 'unavailable',
                                             'reason': 'the harness is down'}


def test_a_call_made_while_the_emergency_stop_is_set_runs_nothing(world):
    world.stop.write_text('', encoding='utf-8')
    db, adapter = _CallDb(_route()), _Adapter([base.CallResult(parsed={})])
    got = _run(_oc(db, adapter), workdir=str(world.tmp))
    assert (got.state, got.detail, adapter.calls) == ('unavailable', 'emergency stop', 0)


@pytest.mark.xfail(strict=True, reason='archeus/core/calls.py:OwnCalls.run line 114, '
                   'os.path.exists answers False for a stop sentinel that cannot be looked up '
                   '(denied), so a call runs under an emergency stop it cannot read; security '
                   'semantics, owner decision')
def test_an_emergency_stop_that_cannot_be_read_still_stops_the_call(world, monkeypatch):
    monkeypatch.setattr(calls, 'os', SimpleNamespace(path=SimpleNamespace(
        exists=lambda p: False)))
    db, adapter = _CallDb(_route()), _Adapter([base.CallResult(parsed={})])
    got = _run(_oc(db, adapter), workdir=str(world.tmp))
    assert (got.state, adapter.calls) == ('unavailable', 0)


def test_a_wrong_answer_is_asked_once_more_and_the_figures_add_up(world):
    db = _CallDb(_route())
    adapter = _Adapter([base.CallResult(parsed=None, usage={'tokens': 3}),
                        base.CallResult(parsed={'ok': 1}, usage={'tokens': 4})])
    got = _run(_oc(db, adapter), workdir=str(world.tmp))
    assert (got.state, got.attempts, got.usage) == ('ok', 2, {'tokens': 7})
    assert adapter.calls == 2


def test_two_wrong_answers_end_the_call_invalid_with_its_problems(world):
    db = _CallDb(_route())
    adapter = _Adapter([base.CallResult(parsed=None), base.CallResult(parsed=None)])
    got = _run(_oc(db, adapter), workdir=str(world.tmp))
    assert (got.state, got.attempts) == ('invalid', 2)
    assert got.detail == 'the answer carried no JSON'
    assert db.writer.ends[-1]['outcome']['state'] == 'invalid'


def test_an_adapter_that_raises_is_a_failed_call_and_its_detail_is_redacted(world):
    token = 'hook_' + 'Q' * 43
    db, adapter = _CallDb(_route()), _Adapter([RuntimeError('leaked ' + token)])
    got = _run(_oc(db, adapter), workdir=str(world.tmp))
    assert got.state == 'failed' and token not in got.detail
    assert db.writer.ends[-1]['outcome']['state'] == 'failed'


def test_a_working_directory_that_cannot_be_made_fails_the_call_before_spawning(world):
    def workdir(rd):
        raise OSError('disk full')
    db, adapter = _CallDb(_route()), _Adapter()
    got = _run(_oc(db, adapter), workdir=workdir)
    assert (got.state, adapter.calls) == ('failed', 0)
    assert db.writer.ends[-1]['spawned'] is False


@pytest.mark.xfail(strict=True, reason="archeus/core/calls.py:OwnCalls.run, a caller's own "
                   'check that raises escapes run() and leaves the route decision open, '
                   'although an adapter error is recorded as a failed call')
def test_a_caller_check_that_raises_still_ends_the_call(world):
    def check(parsed):
        raise RuntimeError('a bug in the check')
    db, adapter = _CallDb(_route()), _Adapter([base.CallResult(parsed={})])
    got = _run(_oc(db, adapter), check=check, workdir=str(world.tmp))
    assert got.state == 'failed'
    assert db.writer.ends[-1]['outcome']['state'] == 'failed'


# ── runtime: the engine and execution loops, one pass or tick at a time ─────

def _loop_db(head=7):
    writer = SimpleNamespace(commit_count=0, waits=[])
    writer.wait_commit = lambda seen, timeout, until=None: writer.waits.append(timeout)
    writer.wake = lambda: None
    return SimpleNamespace(writer=writer, read=lambda: nullcontext(None)), head


def _bounded_step(answer, limit=1000):
    calls_made = [0]

    def step(mid):
        calls_made[0] += 1
        if calls_made[0] > limit:
            raise Runaway('stepped %d times' % calls_made[0])
        return dict(answer) if isinstance(answer, dict) else answer
    step.count = calls_made
    return step


def test_an_engine_pass_with_no_live_mission_waits_its_idle_time_and_goes_idle(monkeypatch):
    db, head = _loop_db()
    monkeypatch.setattr(runtime.outbox, 'head', lambda conn: head)
    monkeypatch.setattr(runtime.queries, 'list_missions', lambda conn: [])
    step = _bounded_step({'changed': False})
    loop = runtime.EngineLoop(SimpleNamespace(step=step), db, idle_s=2.0)
    loop._pass()
    assert (loop.state, loop.observed_seq, db.writer.waits) == ('idle', 7, [2.0])
    assert step.count[0] == 0


def test_an_engine_pass_that_moved_a_mission_returns_without_waiting(monkeypatch):
    db, head = _loop_db()
    monkeypatch.setattr(runtime.outbox, 'head', lambda conn: head)
    monkeypatch.setattr(runtime, '_stamp', lambda conn, mid: ())
    monkeypatch.setattr(runtime.queries, 'list_missions', lambda conn: [
        {'id': 'msn_1', 'state': 'EXECUTING', 'priority': 0, 'version': 1}])
    loop = runtime.EngineLoop(SimpleNamespace(step=_bounded_step({'changed': True})), db)
    loop._pass()
    assert db.writer.waits == [] and loop.state == 'running'


def test_a_parked_mission_is_not_stepped_again_until_its_version_moves(monkeypatch):
    db, head = _loop_db()
    monkeypatch.setattr(runtime.outbox, 'head', lambda conn: head)
    monkeypatch.setattr(runtime, '_stamp', lambda conn, mid: ())
    monkeypatch.setattr(runtime.queries, 'list_missions', lambda conn: [
        {'id': 'msn_1', 'state': 'EXECUTING', 'priority': 0, 'version': 1}])
    step = _bounded_step({'changed': False})
    loop = runtime.EngineLoop(SimpleNamespace(step=step), db)
    loop._pass()
    loop._pass()
    assert step.count[0] == 1 and loop.parked == {'msn_1': (1, ())}


def test_a_stop_requested_before_a_pass_steps_no_mission(monkeypatch):
    db, head = _loop_db()
    monkeypatch.setattr(runtime.outbox, 'head', lambda conn: head)
    monkeypatch.setattr(runtime, '_stamp', lambda conn, mid: ())
    monkeypatch.setattr(runtime.queries, 'list_missions', lambda conn: [
        {'id': 'msn_1', 'state': 'EXECUTING', 'priority': 0, 'version': 1}])
    step = _bounded_step({'changed': True})
    loop = runtime.EngineLoop(SimpleNamespace(step=step), db)
    loop._stop.set()
    loop._pass()
    assert step.count[0] == 0


def _exec_manager(booted, tick):
    return SimpleNamespace(booted=booted, _procs={}, tick=tick)


def test_the_execution_loop_stops_within_its_join_once_asked(monkeypatch):
    monkeypatch.setattr(runtime.ExecLoop, 'EXEC_S', 0.001)
    monkeypatch.setattr(runtime.outbox, 'head', lambda conn: 0)
    seen = threading.Event()
    ticks = [0]

    def tick():
        ticks[0] += 1
        if ticks[0] == 3:
            seen.set()
        if ticks[0] > 100_000:
            raise Runaway('ticked %d times' % ticks[0])
        return False
    db = SimpleNamespace(read=lambda: nullcontext(None))
    loop = runtime.ExecLoop(_exec_manager(True, tick), db)
    loop.start()
    assert seen.wait(5)
    loop.stop()
    assert loop.join(5) is False
    assert loop.state == 'stopped'


def test_the_execution_loop_never_ticks_before_the_engine_has_booted(monkeypatch):
    monkeypatch.setattr(runtime.ExecLoop, 'EXEC_S', 0.001)

    def tick():
        raise Runaway('ticked before boot')
    db = SimpleNamespace(read=lambda: nullcontext(None))
    loop = runtime.ExecLoop(_exec_manager(False, tick), db)
    loop.start()
    time.sleep(0.02)
    loop.stop()
    assert loop.join(5) is False
    assert loop.state == 'stopped'
