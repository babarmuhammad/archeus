"""fyq214 probe for a hand-off that never leaves HANDING_OFF (owner question 113).

Engine.run keeps stepping while the mission has a process in a busy state, and
HANDING_OFF counts as busy. A hand-off whose process never ends therefore holds
run until its total timeout, even though nothing will ever change. The probe
uses a fake clock, so the result does not depend on the machine: a hand-off
that stays open must raise well before the 1000 s budget.

The two plain tests pin what the cap must not cut: a hand-off that leaves within
the manager's pause timeout (120 s, the wait before the kill), and a chain of
hand-offs where each new execution restarts the wait.
"""

from types import SimpleNamespace

import pytest

from archeus.core import engine

ITERATIONS_LIMIT = 5000


class Clock:
    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def _engine(clock, held, step=None):
    """held(now) -> the HANDING_OFF execution ids at clock time *now*."""
    calls = [0]

    def guarded_step(_mission_id):
        calls[0] += 1
        if calls[0] > ITERATIONS_LIMIT:
            raise AssertionError('run did not stop within %d steps' % ITERATIONS_LIMIT)
        return {'changed': False, 'did': None, 'state': 'HANDING_OFF', 'stop': 'waiting'}

    eng = object.__new__(engine.Engine)
    eng.step = step or guarded_step
    eng._handing_off = lambda _m: held(clock.now)
    eng._busy = lambda m: bool(eng._handing_off(m))
    eng.manager = SimpleNamespace(tick=lambda: False)
    eng.poll = 1.0
    return eng


def _patch_clock(monkeypatch, clock):
    monkeypatch.setattr(engine, 'time', SimpleNamespace(monotonic=clock.monotonic,
                                                        sleep=clock.sleep))


@pytest.mark.xfail(strict=True, reason=(
    "archeus/core/engine.py run: a hand-off that never leaves HANDING_OFF is busy for "
    "the whole total timeout; run raises only at the 1000 s deadline, not at a cap"))
def test_a_hand_off_that_never_leaves_handing_off_is_stopped_by_a_cap(monkeypatch):
    clock = Clock()
    _patch_clock(monkeypatch, clock)
    eng = _engine(clock, held=lambda now: frozenset({'exe_stuck'}))
    with pytest.raises(RuntimeError, match='hand-off'):
        eng.run('msn_x', timeout=1000.0, max_steps=200)
    assert clock.now <= 200                     # far below the 1000 s budget


def test_a_hand_off_that_leaves_within_the_pause_timeout_returns_normally(monkeypatch):
    clock = Clock()
    _patch_clock(monkeypatch, clock)
    eng = _engine(clock, held=lambda now: frozenset({'exe_1'}) if now < 100 else frozenset())
    out = eng.run('msn_x', timeout=1000.0, max_steps=200)
    assert out['changed'] is False and clock.now == 100


def test_a_chain_of_hand_offs_restarts_the_wait_for_each_new_execution(monkeypatch):
    clock = Clock()
    _patch_clock(monkeypatch, clock)

    def held(now):
        if now >= 500:
            return frozenset()
        return frozenset({'exe_%d' % (int(now // 100) + 1)})

    eng = _engine(clock, held=held)
    out = eng.run('msn_x', timeout=1000.0, max_steps=200)
    assert out['changed'] is False and clock.now == 500
