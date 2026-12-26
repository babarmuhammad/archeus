"""fyq688: a retry of an APPROVED action approval under the other unclassified flag.

fyq687 pins that a lenient retry (unclassified=False) does not consume a strict approval
(unclassified=True): it asks again and the approval stays APPROVED. The approval is not
stuck: a strict retry still consumes it. The open question (OWNER) is whether the lenient
retry should supersede it and open a fresh PENDING row the user can decide.
"""

import pytest

from archeus.core.domain import entities
from v1.conftest import archeus_home                       # noqa: F401 (fixture)
from v1.integration.conftest import db                     # noqa: F401 (fixture)
from v1.integration.test_policy import Rig, _dispatchable, task

SHELL = {'action_class': 'exec', 'target': 'shell', 'argv': ['sh']}


def _approved_strict(db):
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
    return r, eid, first['approval_id']


def test_a_strict_approval_is_still_consumed_by_a_strict_retry_after_a_lenient_ask(db):
    r, eid, aid = _approved_strict(db)
    lenient = r.do(r.authz.evaluate_action, execution_id=eid, action=SHELL, unclassified=False)
    assert lenient['decision'] == 'ASK'
    used = r.do(r.authz.evaluate_action, execution_id=eid, action=SHELL, unclassified=True)
    assert (used['decision'], used['approval_id']) == ('ALLOW', aid)


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: fyq687 pins the strict approval as still APPROVED after a lenient ask; '
    'superseding it so the user can decide the lenient retry is a product call'))
def test_a_lenient_retry_opens_a_fresh_pending_approval_the_user_can_decide(db):
    r, eid, aid = _approved_strict(db)
    lenient = r.do(r.authz.evaluate_action, execution_id=eid, action=SHELL, unclassified=False)
    assert lenient['decision'] == 'ASK'
    assert lenient['approval_id'] != aid
    fresh = r.one(entities.Approval, id=lenient['approval_id'])
    assert fresh.state == 'PENDING'
    r.decide(fresh)
    again = r.do(r.authz.evaluate_action, execution_id=eid, action=SHELL, unclassified=False)
    assert (again['decision'], again['approval_id']) == ('ALLOW', fresh.id)
