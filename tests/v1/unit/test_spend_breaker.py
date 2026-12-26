"""T-1101 step 1: a mission's spend cap pauses the mission through the existing `pause`
edge, once, with the reason recorded; resume is the existing owner path. Real database,
rows seeded directly in their states, no process, no clock."""

from types import SimpleNamespace

import pytest

from archeus.core.application import commands, resources
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.core.execution.manager import ExecutionManager, pause_over_cap
from archeus.infra.db import Database, rows


@pytest.fixture
def db():
    d = Database.open()
    yield d
    d.close()


def _rig(db, prefs, auth_kind='subscription_oauth', ledger=()):
    """A mission EXECUTING with *prefs* as its resource preferences, one account of
    *auth_kind*, one ended execution, and one ledger row per (tokens_in, tokens_out,
    cost_usd) in *ledger*."""
    who = Ref('system', ids.new_id('principal'))
    mid, eid, aid = ids.new_id('mission'), ids.new_id('execution'), ids.new_id('account')
    pid, tid = ids.new_id('plan'), ids.new_id('task')

    def run(tx, **_):
        tx.insert(entities.Mission(id=mid, workspace_id=ids.GLOBAL_WORKSPACE, title='M',
                                   objective='o', state='EXECUTING', resource_preferences=prefs),
                  actor=who)
        tx.insert(entities.Account(id=aid, harness_id='fake', label='a', auth_kind=auth_kind,
                                   health='AVAILABLE'), actor=who)
        tx.insert(entities.Plan(id=pid, mission_id=mid, state='APPROVED'), actor=who)
        tx.insert(entities.Task(id=tid, plan_id=pid, mission_id=mid, key='t', title='T',
                                kind='code_change', state='RUNNING', max_attempts=1), actor=who)
        tx.insert(entities.Execution(id=eid, task_id=tid, plan_id=pid, mission_id=mid,
                                     attempt=1, state='RUNNING',
                                     harness_id='fake', account_id=aid), actor=who)
        for tin, tout, cost in ledger:
            rd = entities.RouteDecision(
                id=ids.new_id('route_decision'), subject=Ref('task', tid), purpose='planner',
                decided_by='router', result='selected', account_id=aid, harness_id='fake',
                requirements={}, input_snapshot={'accounts': [], 'harnesses': []})
            tx.insert(rd, actor=who)
            tx.insert(entities.UsageLedger(id=ids.new_id('usage_ledger'), execution_id=eid,
                                           route_decision_id=rd.id,
                                           account_id=aid, basis='reported_total',
                                           tokens_in=tin, tokens_out=tout, cost_usd=cost),
                      actor=who)
        tx.append(new_event('mission.updated', Ref('mission', mid), who, payload={},
                            workspace=ids.GLOBAL_WORKSPACE))
    db.writer.execute(run, {})
    return SimpleNamespace(db=db, who=who, mid=mid, aid=aid,
                           missions=commands.Missions(policy=object()))


def _state(rig):
    with rig.db.read() as r:
        return rows.get(r, entities.Mission, rig.mid).entity


def _pause(rig):
    return rig.db.writer.execute(pause_over_cap,
                                 dict(missions=rig.missions, mission_id=rig.mid, actor=rig.who))


def test_cap_off_never_pauses(db):
    rig = _rig(db, None, ledger=[(10 ** 9, 10 ** 9, 999.0)])
    assert _pause(rig) == {'paused': False}
    assert _state(rig).state == 'EXECUTING'


def test_crossing_the_cap_pauses_once_with_the_reason(db):
    rig = _rig(db, {'max_tokens': 400}, ledger=[(300, 200, None)])
    assert _pause(rig) == {'paused': True, 'reason': 'spend cap reached: 500 of 400 tokens'}
    paused = _state(rig)
    assert paused.state == 'PAUSED' and paused.held_from == 'EXECUTING'
    assert _pause(rig) == {'paused': False}              # a paused mission is not paused again
    assert _state(rig).state == 'PAUSED'


def test_subscription_account_is_measured_in_tokens_only(db):
    rig = _rig(db, {'max_cost_usd': 1.0}, ledger=[(100, 0, 9.0)])
    with rig.db.read() as r:
        assert resources.mission_spend(r, rig.mid) == {'tokens': 100, 'cost': None}
    assert _pause(rig) == {'paused': False}              # the cost is not counted, so no cap
    assert _state(rig).state == 'EXECUTING'


def test_api_key_account_is_measured_in_cost(db):
    rig = _rig(db, {'max_cost_usd': 1.5}, auth_kind='api_key', ledger=[(100, 0, 1.0),
                                                                       (100, 0, 1.25)])
    assert _pause(rig) == {'paused': True, 'reason': 'spend cap reached: 2.25 of 1.5 USD'}


def test_unreported_usage_is_none_and_never_crosses(db):
    rig = _rig(db, {'max_tokens': 1, 'max_cost_usd': 0.0}, auth_kind='api_key',
               ledger=[(None, None, None)])
    with rig.db.read() as r:
        assert resources.mission_spend(r, rig.mid) == {'tokens': None, 'cost': None}
    assert _pause(rig) == {'paused': False}


def _manual_pause(tx, *, missions, mission_id, actor):
    return missions.pause(tx, actor=actor, mission_id=mission_id, reason='manual')


def _resume(tx, *, missions, mission_id, actor):
    return missions.resume(tx, actor=actor, mission_id=mission_id)


def test_resume_path_is_the_existing_one(db):
    capped = _rig(db, {'max_tokens': 10}, ledger=[(20, 0, None)])
    manual = _rig(db, None)
    _pause(capped)
    for rig in (capped, manual):
        if rig is manual:
            rig.db.writer.execute(_manual_pause, dict(missions=rig.missions, mission_id=rig.mid,
                                                      actor=rig.who))
        rig.db.writer.execute(_resume, dict(missions=rig.missions, mission_id=rig.mid,
                                            actor=rig.who))
    assert _state(capped).state == _state(manual).state
    assert _state(capped).held_from is None and _state(manual).held_from is None


def test_manager_pass_pauses_the_capped_mission_once(db):
    rig = _rig(db, {'max_tokens': 10}, ledger=[(20, 0, None)])
    m = ExecutionManager.__new__(ExecutionManager)
    m.db, m.actor, m.missions = db, rig.who, rig.missions
    with db.read() as r:
        ms = {x.entity.id: x.entity for x in rows.where(r, entities.Mission)}
    assert m._spend_caps(ms) == 1
    with db.read() as r:
        ms = {x.entity.id: x.entity for x in rows.where(r, entities.Mission)}
    assert m._spend_caps(ms) == 0
    assert _state(rig).state == 'PAUSED'


def test_a_negative_or_boolean_cap_is_refused(db):
    for bad in (-1, True, float('inf')):
        with pytest.raises(ValueError):
            entities.Mission(id='m', workspace_id=ids.GLOBAL_WORKSPACE, title='M', objective='o',
                             resource_preferences={'max_tokens': bad})
