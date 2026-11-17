"""R52 probes for `archeus/core/calls.py` (OwnCalls, the attempt flow with fakes) and
the thread lifecycle of `archeus/core/runtime.py` (EngineLoop and ExecLoop), plus the
busy test that `Engine.run` uses to wait for a mission's processes (engine.py `_busy`).

Every loop is bounded: a step or pass counter raises `Runaway` (a BaseException) past
its limit, every thread is joined with a timeout and asserted not alive, and no
fake sleeps for longer than a few milliseconds.
"""

import threading
from types import SimpleNamespace

import pytest

from archeus.core import engine, runtime


class Runaway(BaseException):
    """A fake was called past its bound: the code under test is looping."""


def _states(*states):
    return [SimpleNamespace(entity=SimpleNamespace(state=s)) for s in states]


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


# ── engine._busy: a live process keeps the mission waited for ─────────────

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

    def tick():
        return False

    def busy(mid):
        polls[0] += 1
        if polls[0] > 50:
            raise Runaway('busy polled %d times' % polls[0])
        return eng._busy_real(mid)

    eng.step, eng.manager = step, SimpleNamespace(tick=tick)
    eng._busy_real = engine.Engine._busy.__get__(eng)
    eng._busy = busy
    with pytest.raises(RuntimeError, match='ran past'):
        eng.run('msn_x', timeout=0.02)
    assert polls[0] >= 1
