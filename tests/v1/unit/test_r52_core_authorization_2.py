"""R52 probes for archeus/core/application/authorization.py, on the store and rig of
test_gaps_core_application_authorization_b.py (its helpers imported, not copied): an
approve replay and an approve after a consumed use (decide, 665-727), an approval used
for another action (evaluate_action, 895-946), a different action hash on an approve
replay, and the reason an expired and ended approval is reported (ineligible, 621-649).
Every command runs through the real writer on a temporary ARCHEUS_HOME.
"""

import pytest

from archeus.core.application import lifecycle
from archeus.core.application.authorization import NotEligible
from archeus.core.domain import entities
from v1.unit.test_gaps_core_application_authorization_b import (
    PAST, PUSH, Rig, _asked_action_approval, _asked_task_approval, tamper)


@pytest.fixture
def db(archeus_home):
    from archeus.infra.db import Database
    d = Database.open()
    yield d
    d.close()


@pytest.fixture
def rig(db):
    return Rig(db)


OTHER = dict(PUSH, target='origin/dev', argv=['git', 'push', 'origin', 'dev'])


def test_an_approve_replay_changes_nothing_and_writes_no_second_event(rig):
    _eid, a = _asked_action_approval(rig)
    first = rig.decide(a)
    assert first['changed'] is True
    head = rig.head()
    again = rig.decide(a)
    assert (again['changed'], again['state'], again['decision']) == (False, 'APPROVED', 'approve')
    assert rig.head() == head


def test_an_approve_replay_carrying_another_action_hash_is_refused_and_changes_nothing(rig):
    _eid, a = _asked_action_approval(rig)
    rig.decide(a)
    head = rig.head()
    with pytest.raises(lifecycle.GuardFailed):
        rig.decide(a, h='0' * 64)
    assert rig.head() == head
    assert rig.one(entities.Approval, id=a.id).state == 'APPROVED'


def test_an_approve_after_the_reject_of_the_same_approval_is_refused_and_keeps_the_reject(rig):
    _mid, a = _asked_task_approval(rig)
    rig.decide(a, 'reject')
    with pytest.raises(lifecycle.IllegalTrigger):
        rig.decide(a, 'approve')
    assert rig.one(entities.Approval, id=a.id).decision == 'reject'


def test_an_approve_after_its_one_use_is_refused_and_cannot_reopen_the_approval(rig):
    eid, a = _asked_action_approval(rig)
    rig.decide(a)
    used = rig.do(rig.authz.evaluate_action, execution_id=eid, action=PUSH)
    assert (used['decision'], used['approval_id']) == ('ALLOW', a.id)
    with pytest.raises(lifecycle.IllegalTrigger):
        rig.decide(a)
    assert rig.one(entities.Approval, id=a.id).state != 'APPROVED'


def test_an_approval_given_for_one_action_never_covers_another_and_is_not_consumed(rig):
    eid, a = _asked_action_approval(rig)
    rig.decide(a)
    out = rig.do(rig.authz.evaluate_action, execution_id=eid, action=OTHER)
    assert out['decision'] == 'ASK' and out['approval_id'] != a.id
    assert rig.one(entities.Approval, id=a.id).state == 'APPROVED'


def test_an_expired_and_ended_approval_is_reported_as_expired_before_its_execution_state(rig):
    eid, a = _asked_action_approval(rig)
    tamper(rig.db, 'approvals', a.id, expires_at=PAST)
    rig.end(eid)
    with pytest.raises(NotEligible) as e:
        rig.decide(a)
    assert e.value.why == 'expired'
    assert rig.one(entities.Approval, id=a.id).state == 'PENDING'
