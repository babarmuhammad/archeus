"""Owner decision 98 at use: an APPROVED approval asked under an older policy version is
never consumed or reused. `evaluate_action` (single-use action grant) and `check_dispatch`
(plan and task grants) both read approvals through `_usable`, so the old row is not used:
the action ask supersedes it through `request` and asks afresh, and a dispatch with no
usable grant asks for the task again.
"""

from archeus.core.domain import entities
from v1.integration.test_policy import Rig, _dispatchable, r, task  # noqa: F401 (fixture r)

PUSH = {'action_class': 'git_push', 'target': 'origin/main',
        'argv': ['git', 'push', 'origin', 'main']}


def test_an_action_grant_asked_under_an_older_policy_is_not_consumed(r):  # noqa: F811
    mid = r.mission()
    r.propose(mid, task('t1', 'write_repo'))
    _dispatchable(r, mid)
    (t,) = r.all(entities.Task)
    eid = r.do(r.work.dispatch_task, task_id=t.id)['execution_id']
    first = r.do(r.authz.evaluate_action, execution_id=eid, action=PUSH)
    assert first['decision'] == 'ASK'
    old = r.one(entities.Approval, id=first['approval_id'])
    r.decide(old)
    assert r.one(entities.Approval, id=old.id).state == 'APPROVED'

    r.rule('USER', 'read', 'ALLOW')                        # the policy version moves
    again = r.do(r.authz.evaluate_action, execution_id=eid, action=PUSH)
    assert again['decision'] == 'ASK'
    assert r.one(entities.Approval, id=old.id).state == 'SUPERSEDED'
    fresh = r.one(entities.Approval, id=again['approval_id'])
    assert fresh.id != old.id and fresh.state == 'PENDING'


def test_a_plan_grant_under_an_older_policy_does_not_dispatch_the_task(r):  # noqa: F811
    mid = r.mission()
    r.propose(mid, task('t1', 'deploy'))
    a = r.pending(mid)
    r.decide(a)
    _dispatchable(r, mid)
    (t,) = r.all(entities.Task)
    (plan_grant,) = [x for x in r.all(entities.Approval, mission_id=mid) if x.kind == 'plan']
    assert plan_grant.state == 'APPROVED' and plan_grant.id == a.id

    r.rule('USER', 'read', 'ALLOW')                        # the policy version moves
    out = r.do(r.work.dispatch_task, task_id=t.id)
    assert out['execution_id'] is None
    assert r.all(entities.Execution) == []
    assert r.pending(mid).kind == 'task'


def test_a_task_grant_under_an_older_policy_is_superseded_and_asked_again(r):  # noqa: F811
    mid = r.mission()
    r.propose(mid, task('t1', 'write_repo'))
    r.rule('MISSION', 'write_repo', 'ASK', scope_ref=mid)
    _dispatchable(r, mid)
    (t,) = r.all(entities.Task)
    assert r.do(r.work.dispatch_task, task_id=t.id)['execution_id'] is None
    granted = r.pending(mid)
    r.decide(granted)

    r.rule('USER', 'read', 'ALLOW')                        # the policy version moves
    out = r.do(r.work.dispatch_task, task_id=t.id)
    assert out['execution_id'] is None
    assert r.one(entities.Approval, id=granted.id).state == 'SUPERSEDED'
    assert r.pending(mid).id != granted.id
