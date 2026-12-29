"""fyq687: an approval asked under the strictest (unclassified) context is not consumed
by a lenient evaluation of the same action.
"""

from archeus.core.domain import entities
from v1.conftest import archeus_home                       # noqa: F401 (fixture)
from v1.integration.conftest import db                     # noqa: F401 (fixture)
from v1.integration.test_policy import Rig, _dispatchable, task

SHELL = {'action_class': 'exec', 'target': 'shell', 'argv': ['sh']}


def test_a_strict_approval_is_not_consumed_under_a_lenient_context(db):
    r = Rig(db)
    r.rule('USER', 'exec', 'ASK')
    mid = r.mission()
    r.propose(mid, task('t1', 'deploy', 'exec'))
    r.decide(r.pending(mid))
    _dispatchable(r, mid)
    (t,) = r.all(entities.Task)
    eid = r.do(r.work.dispatch_task, task_id=t.id)['execution_id']

    first = r.do(r.authz.evaluate_action, execution_id=eid, action=SHELL, unclassified=True)
    assert first['decision'] == 'ASK' and first['approval_id']
    r.decide(r.one(entities.Approval, id=first['approval_id']))

    lenient = r.do(r.authz.evaluate_action, execution_id=eid, action=SHELL, unclassified=False)
    assert lenient['decision'] == 'ASK'
    assert r.one(entities.Approval, id=first['approval_id']).state == 'APPROVED'
