"""fyq1485 (Q143, owner 2026-12-11, option (a) outcome A): a RUNNING execution whose stream has
not grown for IDLE_OUTPUT_S is stopped through the stop path with the reason `output_idle`,
ends ENDED_KILLED and is charged. An unanswered tool call holds the clock (its own result
restarts it), a restart rebuilds the open tool ids before any idle check, and the first
sample only records the baseline.

The end-to-end cases run on a real temp database and the scripted fake agent. The
monotonic clock of the manager module is a fake, so the window is passed by a jump, not a
wait. The clock rules are unit cases on a manager built with __new__ (the fyq656 style).
"""

import os
import time
from types import SimpleNamespace

import pytest

from archeus.core.application import executions as X
from archeus.core.domain import entities
from archeus.core.execution import manager as manager_mod
from archeus.core.execution.manager import ExecutionManager
from archeus.harnesses import base
from archeus.infra.db import Database
from archeus.infra.paths import ExecPaths
from archeus.node.local import LocalNode
from v1.integration.test_execution import Rig, task

IDLE = 1200.0                                       # Q143: the owner's 20 minutes


class Clock:
    def __init__(self):
        self.t = 1000.0

    def monotonic(self):
        return self.t


@pytest.fixture
def clock(monkeypatch):
    c = Clock()
    monkeypatch.setattr(manager_mod, 'time', SimpleNamespace(monotonic=c.monotonic,
                                                             time=time.time))
    return c


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude'))
    monkeypatch.delenv('ARCHEUS_EXECUTION_ID', raising=False)
    return tmp_path


@pytest.fixture
def db(home):
    d = Database.open()
    yield d
    d.close()


@pytest.fixture
def x(db):
    rig = Rig(db)
    yield rig
    rig.cleanup()
    LocalNode.clear_estop()


def _running(x, mid):
    return x.drive(mid, lambda: x.exe(mission_id=mid) is not None
                   and x.exe(mission_id=mid).state == 'RUNNING' and x.exe(mission_id=mid))


def _ended(x, eid):
    return lambda: x.state(eid).state in ('ENDED_KILLED', 'ENDED_OK', 'ENDED_ERROR')


def _quiet(x, eid):
    """The idle clock has read the stream's final size: nothing more is written until the
    fake agent (sleeping) or the test writes."""
    path = ExecPaths(eid).stream
    return lambda: eid in x.manager._procs and \
        x.manager._procs[eid].get('size') == os.path.getsize(path)


def _append(eid, event):
    import json
    with open(ExecPaths(eid).stream, 'a', encoding='utf-8') as f:
        f.write(json.dumps(event) + '\n')


# ── (a) the stop reason: charged like a user stop ───────────────────────────

def test_a_output_idle_is_a_stop_reason_and_charged_like_a_user_stop():
    assert 'output_idle' in entities.STOP_REASONS
    assert 'output_idle' not in X.UNCHARGED


def test_the_default_window_is_twenty_minutes():
    assert manager_mod.IDLE_OUTPUT_S == 1200.0


# ── real database: silent past the window ───────────────────────────────────

def test_a_silent_run_past_the_window_is_stopped_as_output_idle_and_charged(x, clock):
    x.scenarios['t1'] = [{'emit': {'type': 'working'}}, {'sleep': 60}]
    mid = x.ready(task('t1', 'write_repo'))
    e = _running(x, mid)
    x.drive(mid, _quiet(x, e.id))

    clock.t += IDLE
    x.manager.tick()
    assert (x.state(e.id).state, x.state(e.id).stop_reason) == ('STOPPING', 'output_idle')

    x.manager.tick()                                # the STOPPING clock starts here
    clock.t += 1                                    # past grace_s: the STOPPING kill
    x.drive(mid, _ended(x, e.id))
    e = x.state(e.id)
    assert (e.state, e.stop_reason, e.exit_reason, e.charged) == (
        'ENDED_KILLED', 'output_idle', 'killed', True)


def test_a_silent_run_with_an_open_tool_call_is_not_stopped_and_its_result_restarts_the_clock(
        x, clock):
    x.scenarios['t1'] = [{'emit': {'type': 'working'}},
                         {'emit': {'type': 'tool', 'name': 'Read', 'input': {'file_path': 'a.txt'},
                                   'id': 'tu_1'}}, {'sleep': 60}]
    mid = x.ready(task('t1', 'write_repo', 'read'))
    e = _running(x, mid)
    x.drive(mid, lambda: 'tu_1' in x.manager._procs[e.id]['tools_open'])

    clock.t += IDLE                                 # silent, but the call is open
    x.manager.tick()
    assert x.state(e.id).state == 'RUNNING'

    _append(e.id, {'type': 'tool_result', 'tool_use_id': 'tu_1'})
    x.drive(mid, lambda: 'tu_1' not in x.manager._procs[e.id]['tools_open'])
    clock.t += IDLE - 1                             # the window restarted at the result
    x.manager.tick()
    assert x.state(e.id).state == 'RUNNING'

    clock.t += 2
    x.manager.tick()
    assert (x.state(e.id).state, x.state(e.id).stop_reason) == ('STOPPING', 'output_idle')


def test_a_restart_during_an_unanswered_tool_call_does_not_stop_it_after_the_window(
        x, db, clock):
    x.scenarios['t1'] = [{'emit': {'type': 'working'}},
                         {'emit': {'type': 'tool', 'name': 'Read', 'input': {'file_path': 'a.txt'},
                                   'id': 'tu_1'}}, {'sleep': 60}]
    mid = x.ready(task('t1', 'write_repo', 'read'))
    e = _running(x, mid)
    x.drive(mid, lambda: 'tu_1' in x.manager._procs[e.id]['tools_open'])

    second = Rig(db)                                # Core restarts; the process lives on
    second.manager.boot()
    second.drive(mid, lambda: e.id in second.manager._procs
                 and second.manager._procs[e.id]['tools_ready'])
    assert second.manager._procs[e.id]['tools_open'] == {'tu_1'}

    clock.t += IDLE
    second.manager.tick()
    assert second.state(e.id).state == 'RUNNING'

    _append(e.id, {'type': 'tool_result', 'tool_use_id': 'tu_1'})
    second.drive(mid, lambda: not second.manager._procs[e.id]['tools_open'])
    clock.t += IDLE + 1
    second.manager.tick()
    assert (second.state(e.id).state, second.state(e.id).stop_reason) == (
        'STOPPING', 'output_idle')


# ── the clock rules on a manager built with __new__ ─────────────────────────

class _Adapter:
    def __init__(self, status):
        self._status = status

    def status(self, handle):
        return self._status


def _watch_rig(clock, size, state='RUNNING'):
    """A manager whose tick collaborators are stubs and whose stream size is `size()`."""
    m = ExecutionManager.__new__(ExecutionManager)
    m.node = SimpleNamespace(precompacted=lambda eid: False)
    m.start_timeout, m.lost_after, m.grace_s = 60.0, 90.0, 10.0
    m.calls, m.state_now = [], state
    m._tail_budget = lambda e, p: False
    m._hooks = lambda e, p, d: False
    m._control = lambda e, mm, p, d: False
    m._reload = lambda e: SimpleNamespace(id=e.id, state=m.state_now)
    m._offset = lambda e: size()
    m._do = lambda command, **kw: m.calls.append((command, kw))
    p = ExecutionManager._fresh(_Adapter(base.ProcStatus('running')),
                                base.ProcessHandle('exe_1', 4242, 7.0, '.'), 1, 0, None)
    m._procs = {'exe_1': p}
    e = SimpleNamespace(id='exe_1', state=state)
    return m, e, p


def _stops(m):
    return [kw for command, kw in m.calls if command is X.stop]


def test_the_first_sample_records_the_baseline_and_never_stops_or_raises(clock):
    readings = [OSError('unreadable'), 100]
    def size():
        v = readings.pop(0)
        if isinstance(v, Exception):
            raise v
        return v
    m, e, p = _watch_rig(clock, size)
    clock.t += IDLE + 100                           # the window has passed at the first read
    m._watch(e, None, False)                        # unreadable: no decision, no raise
    assert p['size'] is None and _stops(m) == []
    m._watch(e, None, False)                        # first readable sample: baseline only
    assert p['size'] == 100 and _stops(m) == []


def test_growth_restarts_the_clock_and_an_unchanged_size_does_not(clock):
    sizes = [100, 100, 150, 150, 150]
    m, e, p = _watch_rig(clock, lambda: sizes.pop(0))
    m._watch(e, None, False)                        # baseline at 100
    clock.t += IDLE - 1
    m._watch(e, None, False)                        # same size: clock keeps running
    assert _stops(m) == []
    clock.t += 1                                    # 150 arrives: clock restarts here
    m._watch(e, None, False)
    clock.t += IDLE - 1
    m._watch(e, None, False)
    assert _stops(m) == []
    clock.t += 2
    m._watch(e, None, False)
    assert [kw['stop_reason'] for kw in _stops(m)] == ['output_idle']


def test_a_read_error_is_not_silence_and_pauses_the_clock(clock):
    readings = [100, OSError('transient'), 100]
    def size():
        v = readings.pop(0)
        if isinstance(v, Exception):
            raise v
        return v
    m, e, p = _watch_rig(clock, size)
    m._watch(e, None, False)                        # baseline
    clock.t += IDLE + 5
    m._watch(e, None, False)                        # unreadable past the window: no stop
    assert _stops(m) == []
    m._watch(e, None, False)                        # readable again, still silent
    assert _stops(m) == []


@pytest.mark.parametrize('state', ['PAUSING', 'STOPPING', 'HANDING_OFF'])
def test_a_process_not_running_is_never_idled(clock, state):
    m, e, p = _watch_rig(clock, lambda: 100, state=state)
    m._watch(e, None, False)
    clock.t += IDLE + 5
    m._watch(e, None, False)
    assert _stops(m) == []


def test_a_stop_that_lands_in_the_same_pass_is_not_stopped_twice(clock):
    m, e, p = _watch_rig(clock, lambda: 100)
    m._watch(e, None, False)
    clock.t += IDLE + 5
    m.state_now = 'STOPPING'                        # _control moved it in this pass
    m._watch(e, None, False)
    assert _stops(m) == []


def test_a_tool_open_at_adoption_holds_the_clock_until_the_replay_ends(clock):
    """Restart rebuild (proposal section 3): the open ids are replayed from the stream, one
    budget step a tick, and no idle check runs before the replay reaches the stored offset."""
    chunks = [([{'type': 'tool', 'id': 'tu_2'}], 10), ([], 20)]

    class Replay:
        def inspect(self, handle, offset=0):
            events, new = chunks.pop(0)
            return base.Snapshot(tuple(events), new)

    m, e, p = _watch_rig(clock, lambda: 100)
    p['adapter'] = Replay()
    p.update(tools_ready=False, replay=0, replay_to=20, closed=set())
    m._replay_tools(p)
    assert p['tools_ready'] is False and p['tools_open'] == {'tu_2'}
    m._replay_tools(p)
    assert p['tools_ready'] is True and p['tools_open'] == {'tu_2'}


def test_a_tool_result_read_live_before_the_replay_reaches_its_call_closes_it(clock):
    """The live tail reads a result beyond the stored offset before the replay reads the call
    that sits before it: the call must not come back open."""
    chunks = [([{'type': 'tool', 'id': 'tu_3'}], 10), ([], 20)]

    class Replay:
        def inspect(self, handle, offset=0):
            events, new = chunks.pop(0)
            return base.Snapshot(tuple(events), new)

    m, e, p = _watch_rig(clock, lambda: 100)
    p['adapter'] = Replay()
    p.update(tools_ready=False, replay=0, replay_to=20, closed={'tu_3'})
    m._replay_tools(p)
    m._replay_tools(p)
    assert p['tools_ready'] is True and p['tools_open'] == set()
