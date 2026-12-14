"""fyq1617 (follow-up to fyq1606 and to the work.record_review hold): while a held accept waits for
its hand-back waiver, an engine pass does not review the mission again. The review row stands
and the mission stays REVIEWING; the verification worker makes the accept after the waiver."""

from archeus.core.domain import entities
from test_fyq1606_handback_review import _reviewing_with_open_hand_back  # noqa: F401
from v1.conftest import archeus_home  # noqa: F401 (fixture)
from v1.integration.test_skeleton import core  # noqa: F401 (fixture)


def test_an_engine_pass_does_not_review_again_while_an_accept_is_held(core):
    mid, plan_id, eid = _reviewing_with_open_hand_back(core)
    reviewed = []
    real_review = core.reviewer.review

    def counting(mission):
        reviewed.append(mission.id)
        return real_review(mission)
    core.reviewer.review = counting

    core.engine.step(mid)
    core.engine.step(mid)
    assert reviewed == [mid]
    assert [x.state for x in core.all(entities.Review, mission_id=mid)] == ['ACCEPTED']
    assert core.row(entities.Mission, mid).entity.state == 'REVIEWING'
