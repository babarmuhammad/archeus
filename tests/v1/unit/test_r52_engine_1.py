"""R52 probe for Engine.run's total budget on changed steps (owner question 112).

run() checks its deadline after every step, changed or not (owner Q112: the timeout is
a total budget), so repeated changed steps stop at the timeout. The probe
uses a fake clock that advances one second per changed step, so the result does
not depend on the machine.
"""

from types import SimpleNamespace

import pytest

from archeus.core import engine


class Clock:
    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        return self.now


def _engine(step, tick, busy):
    eng = object.__new__(engine.Engine)
    eng.step = step
    eng._busy = busy
    eng.manager = SimpleNamespace(tick=tick)
    eng.poll = 0.001
    return eng


def test_changed_steps_are_stopped_by_the_total_timeout(monkeypatch):
    clock = Clock()
    count = [0]

    def step(_mission_id):
        count[0] += 1
        clock.now += 1.0                        # every changed step takes one second
        return {'changed': True, 'did': 'advance', 'state': 'EXECUTING'}

    monkeypatch.setattr(engine, 'time', SimpleNamespace(monotonic=clock.monotonic,
                                                        sleep=lambda s: None))
    eng = _engine(step, lambda: False, lambda _m: False)
    with pytest.raises(RuntimeError, match='ran past'):
        eng.run('msn_x', timeout=5.0, max_steps=200)
    assert count[0] <= 7                        # the budget is 5 s: stop near the 5th step
