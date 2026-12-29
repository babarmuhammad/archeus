"""T-1744 (PV-20 round 28): gap probes on archeus/core/execution/manager.py for branches
that no test in tests/v1 pins. Each probe names its source lines (manager.py, this tree):

  P1  _awaiting: an e-stop ends the approval wait without reading the approval   (846-851)
  P2  _awaiting: an ended mission ends the approval wait as a cancel             (846-851)
  P3  _first: a gone or finished mission refuses a new execution before any spawn (223-226)
  P4  _spawn: an isolation decision that raises refuses the start, nothing prepared (258-265)
  P5  _spawn: an e-stop after prepare_process refuses and never reaches the spawn  (362-366)
  P6  _workspace: a project with no root raises OSError                           (516-518)
  P7  _stop_account: a lost race skips one execution, a real error propagates      (878-892)
  P8  _spend_caps: a lost race skips one mission, a real error propagates          (915-930)
  P9  _tail: progress is reported only once PROGRESS_S has passed                  (605-606)
  P10 tick: a lost race logs and the pass goes on, a real error propagates         (137-143)

No process, home directory or network: nodes, the DB read and the writer command are fakes
or monkeypatched seams, and no workspace is built (the `_workspace` seam is replaced where
a spawn gets that far).
"""

from contextlib import nullcontext
from types import SimpleNamespace
import logging

import pytest

from archeus.core.application import executions as X
from archeus.core.execution import manager as M
from archeus.core.execution.manager import ExecutionManager


class Race(Exception):
    pass


ADAPTER = SimpleNamespace(id='fake')


class FakeDB:
    def read(self):
        return nullcontext(None)


class FakeNode:
    def __init__(self, isolation=None, disarmed=False):
        self.isolation = isolation
        self._disarmed = disarmed
        self.spawned = []

    def disarmed(self):
        return self._disarmed

    def git_head(self, workdir):
        return None

    def spawn(self, *args, **kw):
        self.spawned.append((args, kw))
        raise AssertionError('a process was spawned')


def _boom(*args, **kw):
    raise AssertionError('must not be reached')


def _raise_runtime(*args, **kw):
    raise RuntimeError('no decision')


def _record(m, command, kw):
    m.events.append((command, kw))
    return {'refused': False, 'paused': True}


def _bare(node=None):
    m = ExecutionManager.__new__(ExecutionManager)
    m.db, m.actor, m.node = FakeDB(), 'test', node or FakeNode()
    m.registry = SimpleNamespace(get=lambda harness_id: ADAPTER)
    m.switches, m.scenarios, m.missions = None, {}, None
    m.usage, m.broker = None, None
    m._procs, m._noted, m._isolation_fault = {}, set(), None
    m._clock = {'accounts': 0.0, 'usage': 0.0, 'isolation': 0.0}
    m.events = []
    m._do = lambda command, **kw: _record(m, command, kw)
    return m


def _commands(m):
    return [c for c, _ in m.events]


def _kws(m, command):
    return [kw for c, kw in m.events if c is command]


def _mission(state='EXECUTING'):
    return SimpleNamespace(id='msn', project_id=None, objective='obj', resource_preferences=None,
                           context_package_id=None, state=state)


def _exe(**over):
    fields = dict(id='exe_1', state='INTENT', process_seq=0, task_id='tsk', harness_id='fake',
                  account_id=None, route_decision_id=None, isolated=None, attempt=1,
                  model='m', effort=None, handoff_from=None, mission_id='msn', workdir=None,
                  branch=None, stream_offset=0, adapter_state=None, usage=None,
                  seed_revision=None)
    fields.update(over)
    return SimpleNamespace(**fields)


def _spawn_rig(monkeypatch, node):
    m = _bare(node)
    m._brief = lambda *a: 'brief'
    task = SimpleNamespace(key='t1', kind='k', estimate=None, action_classes=(), title='T')
    monkeypatch.setattr(M.resources, 'terms_permit', lambda r, adapter: True)
    monkeypatch.setattr(M.rows, 'get', lambda r, kind, key: SimpleNamespace(entity=task))
    monkeypatch.setattr(M.optins, 'effective', lambda r, **kw: frozenset())
    monkeypatch.setattr(M.optins, 'pins', lambda r, **kw: {})
    return m


def _tick_rig(live):
    m = _bare()
    m._read = lambda: (live, {})
    m._spend_caps = lambda missions: 0
    m._orphans = lambda live, disarmed: 0
    m._clock = dict.fromkeys(('accounts', 'usage', 'isolation'), float('inf'))
    return m


# ── P1, P2: the approval wait ───────────────────────────────────────────────

def test_an_estop_ends_an_approval_wait_without_reading_the_approval(monkeypatch):
    m = _bare()
    monkeypatch.setattr(X, 'waiting_approval', _boom)
    m._resume = _boom
    assert m._awaiting(_exe(state='AWAITING_APPROVAL'), _mission(), True) is True
    assert _commands(m) == [X.refuse]
    kw = m.events[0][1]
    assert kw['stop_reason'] == 'disarmed'
    assert kw['reason'] == 'the approval wait ended: emergency stop'


@pytest.mark.parametrize('state', [None, 'CANCELLED', 'COMPLETED', 'FAILED'],
                         ids=['gone', 'cancelled', 'completed', 'failed'])
def test_an_approval_wait_ends_as_a_cancel_when_its_mission_has_ended(monkeypatch, state):
    m = _bare()
    monkeypatch.setattr(X, 'waiting_approval', _boom)
    m._resume = _boom
    mission = None if state is None else _mission(state)
    assert m._awaiting(_exe(state='AWAITING_APPROVAL'), mission, False) is True
    assert _commands(m) == [X.refuse]
    kw = m.events[0][1]
    assert kw['stop_reason'] == 'cancel'
    assert kw['reason'] == 'the approval wait ended: the mission ended'


# ── P3: a new execution of a gone mission ───────────────────────────────────

@pytest.mark.parametrize('state', [None, 'COMPLETED'], ids=['gone', 'completed'])
def test_a_gone_mission_refuses_a_new_execution_before_any_spawn(state):
    m = _bare()
    m._spawn = _boom
    mission = None if state is None else _mission(state)
    assert m._first(_exe(), mission, False) is True
    assert _commands(m) == [X.refuse]
    kw = m.events[0][1]
    assert kw['stop_reason'] == 'cancel'
    assert kw['reason'] == 'the mission is %s' % ('gone' if state is None else state)


# ── P4, P5: the spawn ───────────────────────────────────────────────────────

def test_an_isolation_decision_that_raises_refuses_the_start_before_anything_is_prepared(
        monkeypatch):
    node = FakeNode(isolation=SimpleNamespace(requested=_raise_runtime))
    m = _spawn_rig(monkeypatch, node)
    m._workspace = _boom
    assert m._spawn(_exe(), _mission(), None) is True
    assert _commands(m) == [X.refuse]
    kw = m.events[0][1]
    assert kw['stop_reason'] == 'spawn'
    assert kw['reason'] == 'the isolation decision could not be taken: RuntimeError'
    assert node.spawned == []


def test_an_estop_after_prepare_refuses_and_never_reaches_the_spawn(monkeypatch):
    node = FakeNode(disarmed=True)
    m = _spawn_rig(monkeypatch, node)
    m._workspace = lambda e, mm, t, isolated: ('/wd', None, None)
    assert m._spawn(_exe(), _mission(), None) is True
    assert _commands(m) == [X.prepare_process, X.refuse]
    kw = m.events[1][1]
    assert kw['stop_reason'] == 'disarmed'
    assert kw['reason'] == 'emergency stop: nothing starts'
    assert node.spawned == []


# ── P6: a workspace with no root ────────────────────────────────────────────

@pytest.mark.parametrize('project', [None, SimpleNamespace(entity=SimpleNamespace(root_paths=[]))],
                         ids=['no-row', 'no-roots'])
def test_a_project_without_a_root_is_an_os_error(monkeypatch, project):
    monkeypatch.setattr(M.rows, 'get', lambda r, kind, key: project)
    m = _bare()
    with pytest.raises(OSError, match='has no root'):
        m._workspace(_exe(), SimpleNamespace(id='msn', project_id='prj'),
                     SimpleNamespace(), isolated=False)


# ── P7: the account stop ────────────────────────────────────────────────────

def test_a_lost_race_skips_one_execution_and_the_stop_goes_on(monkeypatch):
    monkeypatch.setattr(M.errors, 'LOST_RACE', (Race,))
    m = _bare()
    m._read = lambda: ([_exe(id=i, account_id='acc', state='RUNNING') for i in 'abc'], {})
    tried = []

    def do(command, **kw):
        tried.append(kw['execution_id'])
        if kw['execution_id'] == 'a':
            raise Race('moved first')
        return {}
    m._do = do
    m._stop_account('acc', 'ceiling', 'the reason')
    assert tried == ['a', 'b', 'c']


def test_a_real_error_in_the_account_stop_propagates_and_stops_there(monkeypatch):
    monkeypatch.setattr(M.errors, 'LOST_RACE', (Race,))
    m = _bare()
    m._read = lambda: ([_exe(id=i, account_id='acc', state='RUNNING') for i in 'abc'], {})
    tried = []

    def do(command, **kw):
        tried.append(kw['execution_id'])
        if kw['execution_id'] == 'b':
            raise RuntimeError('disk full')
        return {}
    m._do = do
    with pytest.raises(RuntimeError, match='disk full'):
        m._stop_account('acc', 'ceiling', 'the reason')
    assert tried == ['a', 'b']


# ── P8: the spend cap pause ─────────────────────────────────────────────────

def _spend_missions():
    return {mid: SimpleNamespace(id=mid, state='EXECUTING', resource_preferences={'max_tokens': 1})
            for mid in ('m1', 'm2')}


def test_a_lost_race_skips_one_capped_mission_and_the_other_is_still_paused(monkeypatch):
    monkeypatch.setattr(M.errors, 'LOST_RACE', (Race,))
    monkeypatch.setattr(M.resources, 'mission_spend', lambda r, mid: 99)
    monkeypatch.setattr(M.resources, 'spend_over_cap', lambda spend, mission: 'over')
    m = _bare()

    def do(command, **kw):
        if kw['mission_id'] == 'm1':
            raise Race('moved first')
        return {'paused': True}
    m._do = do
    assert m._spend_caps(_spend_missions()) == 1


def test_a_real_error_pausing_a_capped_mission_propagates(monkeypatch):
    monkeypatch.setattr(M.errors, 'LOST_RACE', (Race,))
    monkeypatch.setattr(M.resources, 'mission_spend', lambda r, mid: 99)
    monkeypatch.setattr(M.resources, 'spend_over_cap', lambda spend, mission: 'over')
    m = _bare()

    def do(command, **kw):
        if kw['mission_id'] == 'm2':
            raise RuntimeError('disk full')
        return {'paused': True}
    m._do = do
    with pytest.raises(RuntimeError, match='disk full'):
        m._spend_caps(_spend_missions())


# ── P9: the progress interval ───────────────────────────────────────────────

def test_tail_reports_progress_only_once_the_interval_has_passed(monkeypatch):
    clock = [0.5]
    monkeypatch.setattr(M, 'time', SimpleNamespace(monotonic=lambda: clock[0]))
    m = _bare()
    reports = []
    m._progress = lambda e, p: reports.append(p['events'])
    ev = {'type': 'assistant', 'text': 'working'}
    adapter = SimpleNamespace(inspect=lambda handle, offset: SimpleNamespace(
        events=(ev,), offset=offset + 10))
    p = {'adapter': adapter, 'handle': 'h', 'offset': 0, 'events': 0, 'lines': [],
         'usage': None, 'reported': 0.0}
    e = _exe(id='exe_1')
    assert m._tail(e, p) is True
    assert reports == [] and p['events'] == 1
    clock[0] = 1.0
    assert m._tail(e, p) is True
    assert reports == [2]


# ── P10: the pass over live executions ──────────────────────────────────────

def test_a_lost_race_in_one_execution_is_logged_and_the_pass_goes_on(monkeypatch, caplog):
    monkeypatch.setattr(M.errors, 'LOST_RACE', (Race,))
    caplog.set_level(logging.INFO, logger='archeus.execution')
    m = _tick_rig([_exe(id='a'), _exe(id='b')])
    stepped = []

    def step(e, mm, disarmed):
        stepped.append(e.id)
        if e.id == 'a':
            raise Race('moved first')
        return True
    m._step = step
    assert m.tick() == 1
    assert stepped == ['a', 'b']
    assert 'lost a race' in caplog.text


def test_a_real_error_in_one_execution_does_not_stop_the_pass(monkeypatch):
    monkeypatch.setattr(M.errors, 'LOST_RACE', (Race,))
    m = _tick_rig([_exe(id='a'), _exe(id='b')])
    stepped = []

    def step(e, mm, disarmed):
        stepped.append(e.id)
        raise RuntimeError('disk full')
    m._step = step
    m.tick()
    assert stepped == ['a', 'b']
