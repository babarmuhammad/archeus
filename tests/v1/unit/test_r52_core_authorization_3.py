"""R52 probes for check_dispatch (archeus/core/application/authorization.py, 509-563) with
plan approvals: a plan approval covering a step-up ASK item, a plan approval that does
not cover it, two grants on one item, an ended grant beside a plan that is APPROVED, and
several items where only the ASK one needs a grant. The world, the dispatch command and
the readers are those of test_gaps_core_application_authorization_a.py, imported, not
copied. Every command runs through the real writer on a temporary ARCHEUS_HOME.
"""

from archeus.core.domain import entities
from v1.unit.test_gaps_core_application_authorization_a import (
    _check_dispatch, _decisions, _row, _world)


def test_a_plan_approval_with_step_up_covers_a_step_up_ask_item_of_an_approved_plan():
    db, _u, sys_ref, k = _world(plan_state='APPROVED',
                                approvals=[{'kind': 'plan', 'step_up': True}])
    try:
        out = _check_dispatch(db, sys_ref, k)
        assert out['outcome'] == 'covered'
        (d,) = _decisions(db, mission_id=k['mid'])
        assert d.items[0]['covered_by'] is not None
        assert _row(db, entities.Mission, k['mid']).entity.state == 'EXECUTING'
    finally:
        db.close()


def test_a_plan_approval_without_step_up_does_not_cover_a_step_up_ask_item():
    db, _u, sys_ref, k = _world(plan_state='APPROVED',
                                approvals=[{'kind': 'plan', 'step_up': False}])
    try:
        out = _check_dispatch(db, sys_ref, k)
        assert out['outcome'] == 'asked' and out['approval_id'] is not None
        (d,) = _decisions(db, mission_id=k['mid'])
        assert d.items[0]['covered_by'] is None
    finally:
        db.close()


def test_two_live_grants_on_one_item_cover_it_once_and_record_one_decision():
    db, _u, sys_ref, k = _world(plan_state='APPROVED',
                                approvals=[{'kind': 'plan', 'step_up': True},
                                           {'kind': 'task', 'step_up': True}])
    try:
        out = _check_dispatch(db, sys_ref, k)
        assert out['outcome'] == 'covered'
        decisions = _decisions(db, mission_id=k['mid'])
        assert len(decisions) == 1
        assert decisions[0].items[0]['covered_by'] in {
            a.id for a in _approvals(db, k['mid'])}
    finally:
        db.close()


def test_an_ended_plan_approval_beside_an_approved_plan_grants_nothing_for_an_ask_item():
    db, _u, sys_ref, k = _world(plan_state='APPROVED',
                                approvals=[{'kind': 'plan', 'step_up': True,
                                            'state': 'REJECTED'}])
    try:
        out = _check_dispatch(db, sys_ref, k)
        assert out['outcome'] == 'asked'
        (d,) = _decisions(db, mission_id=k['mid'])
        assert d.items[0]['covered_by'] is None
    finally:
        db.close()


def test_several_items_are_all_judged_and_only_the_ask_one_needs_a_grant():
    db, _u, sys_ref, k = _world(classes=('deploy', 'read'), plan_state='APPROVED')
    try:
        out = _check_dispatch(db, sys_ref, k)
        assert out['outcome'] == 'asked'
        (d,) = _decisions(db, mission_id=k['mid'])
        by_class = {i['action']['class']: i['decision'] for i in d.items}
        assert by_class == {'deploy': 'ASK', 'read': 'ALLOW'}
    finally:
        db.close()


def _approvals(db, mid):
    from archeus.core.domain import entities as E
    from archeus.infra.db import rows
    with db.read() as r:
        return [x.entity for x in rows.where(r, E.Approval, mission_id=mid)]
