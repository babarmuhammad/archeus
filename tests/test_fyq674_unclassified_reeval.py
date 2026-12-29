"""fyq674: an approval of an `unclassified` action is judged again with the flag.

p9-design-gate §6.3: an unclassified action is judged as every class the task holds
plus `exec`, the strictest result taken. The first `evaluate_action` does that; the
approval's re-evaluation (`_approve`, action kind) must do it too, or the approval is
superseded and the next hook evaluation asks again.
"""

from archeus.core.domain import entities
from v1.conftest import archeus_home                       # noqa: F401 (fixture)
from v1.integration.conftest import db                     # noqa: F401 (fixture)
from v1.integration.test_policy import Rig, _dispatchable, task

SHELL = {'action_class': 'exec', 'target': 'shell', 'argv': ['sh']}


def test_an_unclassified_action_stays_strictest_after_its_approval(db):
    r = Rig(db)
    r.rule('USER', 'exec', 'ALLOW')
    mid = r.mission()
    r.propose(mid, task('t1', 'deploy', 'exec'))
    r.decide(r.pending(mid))                                 # the plan, deploy in it, is approved
    _dispatchable(r, mid)
    (t,) = r.all(entities.Task)
    eid = r.do(r.work.dispatch_task, task_id=t.id)['execution_id']

    first = r.do(r.authz.evaluate_action, execution_id=eid, action=SHELL, unclassified=True)
    assert first['decision'] == 'ASK' and first['approval_id']
    a = r.one(entities.Approval, id=first['approval_id'])
    assert a.step_up is True                                 # the deploy class asks with a step-up

    r.decide(a)
    used = r.do(r.authz.evaluate_action, execution_id=eid, action=SHELL, unclassified=True)
    assert (used['decision'], used['approval_id']) == ('ALLOW', a.id)
