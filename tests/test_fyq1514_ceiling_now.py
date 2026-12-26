"""fyq1514 (C5, triage T-2737 finding 3): a ceiling hand-off is a stop that acts at once, as a
limit does. `ceiling` is in manager._NOW, so the pass that finds the hand-off kills the process
on the next pass, not after PAUSE_TIMEOUT_S (120 s).

The tick is the real ExecutionManager.tick(): the usage pass (_ceilings, _ceiling_of,
_stop_account) and the hand-off control (_control) run as written. Faked: the database (a dict
of executions with request_handoff applied to it), the node (kill and flag recorded), the usage
feed (one window at 95 %), the per-execution watch step (_step calls _control directly, since
the watch reads a real process), and the orphan and spend passes. No process, no native call."""

import contextlib
import time
from types import SimpleNamespace

import pytest

from archeus.core.execution import manager as M

ACCOUNT = SimpleNamespace(id='acc', harness_id='fake', home_ref=None)
POLICY = SimpleNamespace(entity=SimpleNamespace(allocation_pct=80))


class _Node:
    def __init__(self):
        self.kills, self.flags = [], []

    def disarmed(self):
        return False

    def set_flag(self, execution_id, flag):
        self.flags.append(flag)

    def kill(self, adapter, handle, reason):
        self.kills.append(reason)


@pytest.fixture
def world(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(M.time, 'monotonic', lambda: now[0])
    monkeypatch.setattr(M.rows, 'get', lambda r, kind, id_: SimpleNamespace(entity=ACCOUNT))
    monkeypatch.setattr(M.rows, 'where', lambda r, kind, **kw: [POLICY])

    store = {'x': SimpleNamespace(id='x', state='RUNNING', stop_reason=None, account_id='acc',
                                  mission_id='mis')}
    missions = {'mis': SimpleNamespace(id='mis', state='EXECUTING')}
    calls = []

    m = M.ExecutionManager.__new__(M.ExecutionManager)
    m.node = _Node()
    m.broker = None
    m.pause_timeout, m.grace_s = M.PAUSE_TIMEOUT_S, 10.0
    m.db = SimpleNamespace(read=lambda: contextlib.nullcontext(object()))
    m.usage = SimpleNamespace(read=lambda account: {
        'windows': {'5h': 95.0}, 'observed_at': time.time(), 'source': 'feed'})
    m._ask_usage = lambda: None
    m._procs = {'x': {'adapter': object(), 'handle': object(), 'since': None, 'flagged': False}}
    m._clock = {'accounts': 1000.0, 'usage': 0.0, 'isolation': 1000.0}

    def _do(command, **kw):
        name = command.__name__
        calls.append(name)
        if name == 'request_handoff':
            e = store[kw['execution_id']]
            e.state, e.stop_reason = 'HANDING_OFF', kw['stop_reason']
        return {'refused': False, 'moved': 0}
    m._do = _do
    m._read = lambda: ([e for e in store.values() if e.state != 'ENDED'], missions)
    m._reload = lambda e: store[e.id]
    m._step = lambda e, mission, disarmed: m._control(e, mission, m._procs[e.id], disarmed)
    m._orphans = lambda live, disarmed: 0
    m._spend_caps = lambda missions: 0
    return SimpleNamespace(m=m, now=now, store=store, calls=calls)


def test_a_ceiling_hand_off_is_killed_on_the_next_pass_not_after_the_pause_timeout(world):
    m, now = world.m, world.now
    m.tick()                                     # pass 1: the usage pass finds the ceiling
    assert world.store['x'].state == 'HANDING_OFF'
    assert world.store['x'].stop_reason == 'ceiling'
    assert m.node.kills == []                    # not killed in the pass that asked for it

    before = now[0]
    m.tick()                                     # pass 2: the hand-off is acted on at once
    assert now[0] == before                      # no time passed: no waiting
    assert m.node.kills == ['ceiling']
    assert 'ceiling' in M._HANDOFF_NOW          # the hand-off only (fyq1567 F8)
    assert 'ceiling' not in M._NOW              # a STOPPING ceiling keeps its grace


def test_a_limit_hand_off_is_still_killed_at_once(world):
    world.store['x'].state, world.store['x'].stop_reason = 'HANDING_OFF', 'limit'
    world.m.tick()
    assert world.m.node.kills == ['limit']


def test_a_pressure_hand_off_still_waits_for_a_boundary(world):
    world.store['x'].state, world.store['x'].stop_reason = 'HANDING_OFF', 'pressure'
    world.m.tick()
    assert world.m.node.kills == []              # not in _NOW: only the pause timeout ends it
