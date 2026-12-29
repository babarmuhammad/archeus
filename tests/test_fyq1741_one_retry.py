"""fyq1741 (owner Q446): a planning or review round that failed for a passing reason gets one
automatic new try, then the person is asked as before."""

import pytest

from archeus.core.domain.values import Ref
from archeus.core.planning import worker as W
from v1.unit import test_gaps_core_planning_worker as P
from v1.unit.test_gaps_core_verification_worker import rig as review_rig  # noqa: F401

rig = P.rig


def _round(rig, *results):
    mid = rig.mission_row(state='PLANNING')

    def answer(state):
        def run(**_kw):
            rig.rdid = P.new_id('route_decision')
            rig.call_row()
            return P.call_result(state, P.task_answer() if state == 'ok' else None, rig.rdid)
        return run
    rig.calls.script(*[r if isinstance(r, Exception) else answer(r) for r in results])
    rig.fire('mission.updated', Ref('mission', mid), payload={'fields': ['requirements']})
    for _ in range(W.MAX_ATTEMPTS + 3):
        rig.worker.pass_once()
    return rig.mission().planning_blocked


@pytest.mark.parametrize('state', ['timeout', 'unavailable'])
def test_a_passing_call_failure_is_tried_once_more(rig, state):
    assert _round(rig, state, 'ok') is None
    assert len(rig.calls.seen) == 2


def test_after_the_one_retry_the_person_is_asked(rig):
    assert _round(rig, 'timeout')['outcome'] == 'timeout'
    assert len(rig.calls.seen) == 2


@pytest.mark.parametrize('state', ['invalid', 'failed', 'gated', 'model_unavailable'])
def test_another_call_failure_is_not_retried(rig, state):
    assert _round(rig, state)['outcome'] == state
    assert len(rig.calls.seen) == 1


def test_a_read_error_gets_one_more_try_and_a_bug_does_not(rig):
    assert _round(rig, OSError('rig: unreadable'))['outcome'] == 'failed'
    assert len(rig.calls.seen) == W.MAX_ATTEMPTS + 1


def test_the_refused_independent_try_of_a_review_is_not_one_of_its_two(review_rig):  # noqa: F811
    r = review_rig(mission_state='REVIEWING', task_state='SUCCEEDED', calls=object())
    r.drow(outcome={'state': 'unavailable'}, requirements={'forbidden': {'accounts': ['a']}})
    r.drow(outcome={'state': 'timeout'}, requirements={'forbidden': {}})
    assert ('review', r.mid) in r.plan()
    r.drow(outcome={'state': 'timeout'}, requirements={'forbidden': {}})
    assert ('review', r.mid) not in r.plan()
