"""Round 53 (fyq310). A route consent asked under another policy version is superseded
the way `authorization.request` supersedes an action, plan or task approval (owner
decision 408, keep as built: any policy change makes an earlier approval stale at
request and at use). `_usable` takes its step-up as a required argument, so no caller
can leave the step-up check out by accident (owner decision 98).
"""

import inspect
from types import SimpleNamespace

from archeus.core.application import authorization, resources
from archeus.core.domain import entities
from v1.integration.test_policy import Rig, r, task  # noqa: F401 (fixture r)


def _ask_route(tx, *, actor, mission, plan, task, route):
    a, new = resources.request_route(tx, actor=actor, mission=mission, plan=plan, task=task,
                                     route=route)
    return a.id, new


def test_a_route_consent_asked_under_an_older_policy_is_superseded(r):  # noqa: F811
    mid = r.mission()
    r.propose(mid, task('t1', 'write_repo'))
    (plan,) = r.all(entities.Plan, mission_id=mid)
    (t,) = r.all(entities.Task)
    m = r.one(entities.Mission, id=mid)
    route = SimpleNamespace(id='route_decision_fyq310', harness_id='claude', account_id='acc-b',
                            account_ref=None, explanation='the primary account is spent',
                            policy_decision_id=None)
    first, new = r.do(_ask_route, mission=m, plan=plan, task=t, route=route)
    assert new
    same, new = r.do(_ask_route, mission=m, plan=plan, task=t, route=route)
    assert (same, new) == (first, False)                  # same policy: the same row

    r.rule('USER', 'read', 'ALLOW')                       # the policy version moves
    fresh, new = r.do(_ask_route, mission=m, plan=plan, task=t, route=route)
    assert new and fresh != first
    assert r.one(entities.Approval, id=first).state == 'SUPERSEDED'
    with r.db.read() as c:
        current = authorization.policy_version(authorization.user_rules(c))
    assert r.one(entities.Approval, id=fresh).policy_version == current


def test_usable_takes_its_step_up_as_a_required_argument():
    assert inspect.signature(authorization._usable).parameters['step_up'].default is (
        inspect.Parameter.empty)
