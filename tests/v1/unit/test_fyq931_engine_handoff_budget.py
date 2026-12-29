"""OWNER pin (T-3154): with the default timeout (60 s) a hand-off that is still
stuck at 100 s reports the generic overrun, because the 150 s hand-off cap is
never reached inside the 60 s deadline. Owner to choose: a hand-off budget of
150 s inside a 60 s run, or the cap shortened to the run's timeout. Until then
this stays a strict xfail so the choice cannot drift silently.
"""
from types import SimpleNamespace

import pytest

from archeus.core import engine


class _Clock:
    def __init__(self, *ticks):
        self.ticks = list(ticks)

    def monotonic(self):
        return self.ticks.pop(0)

    def sleep(self, s):
        pass


@pytest.mark.xfail(strict=True, reason='owner decides the hand-off budget (T-3154)')
def test_a_hand_off_stuck_past_the_deadline_still_names_the_cap(monkeypatch):
    stub = SimpleNamespace(
        poll=0.0,
        step=lambda mid: {'changed': False},
        manager=SimpleNamespace(tick=lambda: False),
        _busy=lambda mid: True,
        _handing_off=lambda mid: frozenset({'execution_1'}),
    )
    monkeypatch.setattr(engine, 'time', _Clock(0.0, 0.0, 100.0))
    with pytest.raises(RuntimeError, match='hand-off ran past'):
        engine.Engine.run(stub, 'mission_1')
