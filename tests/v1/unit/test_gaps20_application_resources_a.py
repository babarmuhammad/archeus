"""T-1646: gap probes for archeus/core/application/resources.py escalation, approved
fallbacks and the task snapshot head (476-553). Real database on the test's own
ARCHEUS_HOME, the routing rig for a real mission, plan and task, every write through
the writer.

Probes already pinned by test_gaps3_core_application_resources_breaker.py (integration,
not repeated): the APPROVED-route negatives of _approved_fallbacks (test_gaps3_04), the
route_wait latest-decision, boundary and other-task cases (test_gaps3_05 to 07, and the
recovered-means-no-wait assertion), and the crashing default_account why_not (test_gaps3_08).
No test in tests/ names _escalation, and no test asserts the positive filter of
_approved_fallbacks (sorted, unique, one task and one plan).
"""

import hashlib
import time

import pytest

from archeus.core.application import authorization, commands, resources
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.core.routing import router as R
from archeus.infra.db import Database
from v1.integration.test_routing import Rig
from v1.integration.test_policy import task

FUTURE = '2099-01-01T00:00:00.000Z'


@pytest.fixture
def db(archeus_home):
    d = Database.open()
    yield d
    d.close()


@pytest.fixture
def r(db):
    return Rig(db)


def _plan(rig, mid):
    with rig.db.read() as c:
        return commands.active_plan(c, mid).entity


def _route(rig, *, task_id, mission_id, candidates):
    time.sleep(0.02)                # created_at is ms-stamped; Windows time.time ticks ~16 ms
    rd = entities.RouteDecision(
        id=ids.new_id('route_decision'), subject=Ref('task', task_id), result='selected',
        mission_id=mission_id, task_id=task_id, candidates=candidates, harness_id='fake',
        decided_by='router', requirements={}, input_snapshot={})

    def run(tx, actor):
        tx.insert(rd, actor=actor)
        tx.append(new_event('route.decided', Ref('route_decision', rd.id), actor,
                            payload={'result': 'selected'}))
    rig.do(run, who=rig.system)


def _failed(rig, *, task_id, plan_id):
    time.sleep(0.02)
    v = entities.Verification(id=ids.new_id('verification'), subject=Ref('task', task_id),
                              verifier='code', plan_id=plan_id, state='FAILED')

    def run(tx, actor):
        tx.insert(v, actor=actor)
        tx.append(new_event('verification.state_changed', Ref('verification', v.id), actor,
                            payload={'state': 'FAILED'}))
    rig.do(run, who=rig.system)


def _approval(rig, *, kind, state, plan_id, mission_id, task_id, account):
    digest = hashlib.sha256(ids.new_id('approval').encode()).hexdigest()
    with rig.db.read() as c:
        pv = authorization.policy_version(authorization.user_rules(c))
    a = entities.Approval(
        id=ids.new_id('approval'), kind=kind, subject=Ref('task', task_id),
        action_hash=digest, requested_by=rig.user.id, mission_id=mission_id,
        plan_id=plan_id, task_id=task_id, state=state, expires_at=FUTURE, policy_version=pv,
        items=({'task': 't1', 'resource': {'harness': 'fake', 'account': account}},))

    def run(tx, actor):
        tx.insert(a, actor=actor)
        tx.append(new_event('approval.state_changed', Ref('approval', a.id), actor,
                            payload={'state': state}))
    rig.do(run, who=rig.system)


def _escalation(rig, t):
    with rig.db.read() as c:
        return resources._escalation(c, t)


def test_escalation_needs_a_lowered_route_and_a_later_failure(r):
    mid = r.mission('M')
    r.propose(mid, task('t1', 'write_repo'))
    (t,) = r.all(entities.Task, mission_id=mid)
    plan = _plan(r, mid)
    assert _escalation(r, t) is None                                    # no route decision

    lowered = ({'harness': 'fake', 'lowered_to': 'small', 'eliminated_at_step': None},)
    _route(r, task_id=t.id, mission_id=mid, candidates=lowered)
    _failed(r, task_id=t.id, plan_id=plan.id)
    assert _escalation(r, t) == {'from': 'small', 'to': R.TIERS[R.TIERS.index('small') + 1]}

    _route(r, task_id=t.id, mission_id=mid, candidates=(
        {'harness': 'fake', 'lowered_to': 'mid', 'eliminated_at_step': 'health'},))
    assert _escalation(r, t) is None                                    # the lowering was eliminated

    _route(r, task_id=t.id, mission_id=mid, candidates=(
        {'harness': 'fake', 'lowered_to': 'mid', 'eliminated_at_step': None},))
    assert _escalation(r, t) is None                                    # the failure is older than this route


def test_approved_fallbacks_filters_task_plan_state_and_kind(r):
    mid = r.mission('M')
    r.propose(mid, task('t1', 'write_repo'))
    (t,) = r.all(entities.Task, mission_id=mid)
    plan = _plan(r, mid)
    mid2 = r.mission('M2')
    r.propose(mid2, task('t9', 'write_repo'))
    (t2,) = r.all(entities.Task, mission_id=mid2)
    plan2 = _plan(r, mid2)
    _approval(r, kind='route', state='APPROVED', plan_id=plan.id, mission_id=mid,
              task_id=t.id, account='zeta')
    _approval(r, kind='route', state='APPROVED', plan_id=plan.id, mission_id=mid,
              task_id=t.id, account='alpha')
    _approval(r, kind='route', state='APPROVED', plan_id=plan.id, mission_id=mid,
              task_id=t.id, account='alpha')
    _approval(r, kind='route', state='REJECTED', plan_id=plan.id, mission_id=mid,
              task_id=t.id, account='mid')
    _approval(r, kind='task', state='APPROVED', plan_id=plan.id, mission_id=mid,
              task_id=t.id, account='kind')
    _approval(r, kind='route', state='APPROVED', plan_id=plan2.id, mission_id=mid2,
              task_id=t2.id, account='elsewhere')
    with r.db.read() as c:
        assert resources._approved_fallbacks(c, t, plan) == ['alpha', 'zeta']
