"""Owner round 52, Q312: a planning or intent round that raises is held (consumers.Hold)
for a per-seq budget, and only then recorded as quarantined. Today the first failure is
recorded at once as an `error:` effect and the cursor moves past the event.
"""

import pytest

from archeus.core.domain import ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from v1.unit.test_gaps_core_missions_intent import make  # noqa: F401  (fixture)
from v1.unit.test_gaps_core_planning_worker import rig, started  # noqa: F401  (fixture)


@pytest.mark.xfail(strict=True, reason='planning worker _handle records error: at the first '
                   'failure (worker.py except clause); owner Q312 wants consumers.Hold for a '
                   'per-seq budget, then quarantined')
def test_q312_a_failing_planning_round_is_held_then_quarantined(rig, monkeypatch):
    mid, seq = started(rig)

    def boom(mission_id, round_seq, why):
        raise ValueError('rig: the answer was malformed beyond repair')

    monkeypatch.setattr(rig.worker, 'plan', boom)
    assert rig.worker.pass_once()['changed'] is False
    assert rig.effect(seq) is None
    assert rig.worker.pass_once()['changed'] is False
    assert rig.worker.pass_once()['changed'] is True
    assert rig.effect(seq).startswith('quarantined: ValueError')


@pytest.mark.xfail(strict=True, reason='intent worker _handle records error: at the first '
                   'failure (mission/intent.py except clause); owner Q312 wants consumers.Hold '
                   'for a per-seq budget, then quarantined')
def test_q312_b_failing_intent_round_is_held_then_quarantined(make):
    r = make()
    dead = new_event('message.created', Ref('message', ids.new_id('message')), r.user,
                     payload={'author': 'user'})
    (seq,) = r.put(events=[dead])
    assert r.pass_once()['changed'] is False
    assert r.pass_once()['changed'] is False
    assert r.pass_once()['changed'] is True
    assert r.effect(seq).startswith('quarantined: AttributeError')
