import pytest

from archeus.core.application import commands, resources
from archeus.core.domain import entities
from archeus.infra.db import rows
from v1.conftest import archeus_home  # noqa: F401
from v1.integration.conftest import db  # noqa: F401
from v1.integration.test_policy import AUTO, Rig as PolicyRig
from v1.integration.test_routing import Rig


@pytest.fixture
def r(db):
    return Rig(db)


@pytest.fixture
def p(db):
    return PolicyRig(db)


def _plan(rig, mid):
    with rig.db.read() as c:
        return commands.active_plan(c, mid).entity


def _state(rig, a):
    with rig.db.read() as c:
        return rows.get(c, entities.Approval, a.id).entity.state


def _chat_mission(rig):
    return rig.do(commands.create_mission, who=rig.user, title='M', objective='o',
                  success_criteria=[AUTO], origin='conversation')['id']


def test_a_fallback_granted_under_an_older_policy_is_not_exported(r):
    a = r.account('A', priority=1)
    b = r.account('B', priority=2, fallback='ask')
    r.feed.set(a, '5h', 100)
    r.feed.set(b, '5h', 79)
    mid = r.ready()
    (t,) = r.all(entities.Task, mission_id=mid)
    plan = _plan(r, mid)
    r.dispatch(mid)
    r.decide(r.pending(mid))
    with r.db.read() as c:
        assert resources._approved_fallbacks(c, t, plan) == [b]
    r.rule('USER', 'install', 'ASK')
    with r.db.read() as c:
        assert resources._approved_fallbacks(c, t, plan) == []
    out = r.dispatch(mid)
    assert out['execution_id'] is None
    assert r.pending(mid).kind == 'route'
    assert r.all(entities.Execution) == []


def test_a_pending_route_asked_under_an_older_policy_is_refused_on_decide(r):
    a = r.account('A', priority=1)
    b = r.account('B', priority=2, fallback='ask')
    r.feed.set(a, '5h', 100)
    r.feed.set(b, '5h', 79)
    mid = r.ready()
    r.dispatch(mid)
    ap = r.pending(mid)
    r.rule('USER', 'install', 'ASK')
    out = r.decide(ap)
    assert (out['state'], out['changed']) == ('SUPERSEDED', False)
    assert _state(r, ap) == 'SUPERSEDED'
    assert r.all(entities.Execution) == []


def test_a_pending_start_asked_under_an_older_policy_is_superseded_and_asked_again(p):
    mid = _chat_mission(p)
    assert p.do(p.authz.gate_start, mission_id=mid)['waiting'] == 'approval_required'
    first = p.pending(mid)
    p.rule('USER', 'mission.start', 'ASK')
    assert p.do(p.authz.gate_start, mission_id=mid)['waiting'] == 'approval_required'
    assert _state(p, first) == 'SUPERSEDED'
    second = p.pending(mid)
    assert second.id != first.id and second.policy_version != first.policy_version


def test_a_pending_start_asked_under_an_older_policy_cannot_start_the_mission(p):
    mid = _chat_mission(p)
    p.do(p.authz.gate_start, mission_id=mid)
    a = p.pending(mid)
    p.rule('USER', 'mission.start', 'ASK')
    out = p.decide(a)
    assert (out['state'], out['changed']) == ('SUPERSEDED', False)
    assert p.m(mid).state == 'CREATED'
    assert _state(p, a) == 'SUPERSEDED'
