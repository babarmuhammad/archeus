"""engine.run: a hand-off past its cap is named as such, not as the generic deadline.

Finding fyq750 #103-2. The default timeout (60 s) is shorter than the hand-off cap
(PAUSE_TIMEOUT_S + 30 = 150 s), so the deadline check must not fire before the cap
check. The clock is replaced in the engine module only, so no real time passes.
"""
from types import SimpleNamespace

import pytest

from archeus.core import engine


class _Clock:
    def __init__(self, *ticks):
        self.ticks = list(ticks)
        self.sleeps = []

    def monotonic(self):
        return self.ticks.pop(0)

    def sleep(self, s):
        self.sleeps.append(s)


def _stub(handing_off):
    return SimpleNamespace(
        poll=0.0,
        step=lambda mid: {'changed': False},
        manager=SimpleNamespace(tick=lambda: False),
        _busy=lambda mid: True,
        _handing_off=handing_off,
    )


def _run(monkeypatch, stub, clock, **kw):
    monkeypatch.setattr(engine, 'time', clock)
    return engine.Engine.run(stub, 'mission_1', **kw)


def test_a_stuck_hand_off_names_the_cap_not_the_generic_deadline(monkeypatch):
    # clock: deadline at 0 + 60; first idle pass at 0 (hand-off first seen), second at 200 (past 150 cap)
    clock = _Clock(0.0, 0.0, 200.0)
    with pytest.raises(RuntimeError, match='hand-off ran past'):
        _run(monkeypatch, _stub(lambda mid: frozenset({'execution_1'})), clock)


def test_a_run_with_nothing_handing_off_keeps_the_generic_timeout_words(monkeypatch):
    clock = _Clock(0.0, 0.0, 200.0)
    with pytest.raises(RuntimeError, match='its executions ran past 60s'):
        _run(monkeypatch, _stub(lambda mid: frozenset()), clock)

