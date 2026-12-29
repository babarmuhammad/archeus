import pytest

from archeus.core.application import commands, executions as X
from archeus.core.domain import entities
from archeus.infra.db import rows
from v1.conftest import archeus_home  # noqa: F401
from v1.integration.conftest import db  # noqa: F401
from v1.integration.test_execution import DONE, TOOL, x  # noqa: F401
from v1.integration.test_policy import AUTO, Rig as PolicyRig, task


@pytest.fixture
def p(db):
    return PolicyRig(db)


def _state(rig, a):
    with rig.db.read() as c:
        return rows.get(c, entities.Approval, a.id).entity.state


def _chat_mission(rig):
    return rig.do(commands.create_mission, who=rig.user, title='M', objective='o',
                  success_criteria=[AUTO], origin='conversation')['id']


def test_a_stale_pending_plan_decided_is_superseded_and_asked_again(p):
    mid = p.mission()
    p.propose(mid, task('t1', 'deploy'))
    old = p.pending(mid)
    p.rule('USER', 'install', 'ASK')
    out = p.decide(old)
    new = p.pending(mid)
    assert (out['state'], out['changed']) == ('SUPERSEDED', False)
    assert _state(p, old) == 'SUPERSEDED'
    assert new.kind == 'plan' and new.id != old.id
    assert new.policy_version != old.policy_version
    assert out['replacement'] == new.id
    assert p.m(mid).state == 'APPROVAL_REQUIRED'


def test_a_stale_pending_start_decided_is_superseded_and_asked_again(p):
    mid = _chat_mission(p)
    p.do(p.authz.gate_start, mission_id=mid)
    old = p.pending(mid)
    p.rule('USER', 'mission.start', 'ASK')
    out = p.decide(old)
    new = p.pending(mid)
    assert (out['state'], out['changed']) == ('SUPERSEDED', False)
    assert new.kind == 'start' and new.id != old.id
    assert out['replacement'] == new.id
    assert p.m(mid).state == 'CREATED'


def test_a_stale_action_approval_decided_keeps_its_execution_waiting(x):
    x.scenarios['t1'] = [TOOL('Bash', 'git push origin main'), DONE]
    mid = x.ready_approved(task('t1', 'write_repo', 'git_push'))
    e = x.drive(mid, lambda: (x.exe(mission_id=mid) is not None
                              and x.exe(mission_id=mid).state == 'AWAITING_APPROVAL'
                              and x.exe(mission_id=mid)))
    old = x.pending(mid)
    x.rule('USER', 'install', 'ASK')
    out = x.decide(old)
    new = x.pending(mid)
    assert (out['state'], out['changed']) == ('SUPERSEDED', False)
    assert (new.kind, new.execution_id) == ('action', e.id) and new.id != old.id
    assert x.do(X.approval_answered, execution_id=e.id)['state'] == 'AWAITING_APPROVAL'
    assert x.state(e.id).state == 'AWAITING_APPROVAL'
