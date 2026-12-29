"""T-1717 (automations): what no test pinned yet. The event that armed a rule never
fires it; enabling an enabled rule is a no-op; an action that is not enable, disable or
archive is refused; an archived rule cannot be enabled again; a schedule is not due
before its time and is due exactly at it; `simulate` stops at its limit; and a
re-delivered event claims its run once. The rig is the one test_gaps_core_application_
automations uses: a real archeus.db, commands submitted straight to the writer."""

import pytest

from archeus.core.application import automations as A, lifecycle
from archeus.core.domain import entities, events
from v1.unit.test_gaps_core_application_automations import EVERY, Rig, iso


@pytest.fixture
def frozen(monkeypatch):
    now = [iso(0)]

    def at(minutes):
        now[0] = iso(minutes)
    monkeypatch.setattr(events, 'now_iso', lambda: now[0])
    return at


@pytest.fixture
def rig(frozen):
    r = Rig()
    yield r
    r.close()


def test_the_event_that_armed_an_automation_never_fires_it(rig):
    aid = rig.automation(enable=False)
    armed = rig.seed()
    rig.do(A.set_state, actor=rig.admin, automation_id=aid, action='enable')
    assert rig.row(entities.Automation, aid).entity.armed_seq == armed['seq']
    assert rig.react(armed['seq']) == {'runs': [], 'settled': None}
    (run_id,) = rig.react(rig.seed()['seq'])['runs']
    assert rig.run(run_id).state == 'MISSION_CREATED'


def test_enabling_an_enabled_automation_changes_nothing(rig):
    aid = rig.automation()
    armed = rig.row(entities.Automation, aid).entity.armed_seq
    rig.seed()
    assert rig.do(A.set_state, actor=rig.admin, automation_id=aid,
                  action='enable')['changed'] is False
    assert rig.row(entities.Automation, aid).entity.armed_seq == armed
    assert len(rig.events('automation.state_changed')) == 1


@pytest.mark.parametrize('action', [None, 'ENABLE', 'enable ', True, 1])
def test_an_action_that_is_not_enable_disable_or_archive_is_refused_and_writes_nothing(
        rig, action):
    aid = rig.automation(enable=False)
    with pytest.raises(ValueError):
        rig.do(A.set_state, actor=rig.admin, automation_id=aid, action=action)
    assert rig.row(entities.Automation, aid).entity.state == 'DRAFT'
    assert rig.events('automation.state_changed') == []


def test_an_archived_automation_cannot_be_enabled_again(rig):
    aid = rig.automation()
    rig.do(A.set_state, actor=rig.admin, automation_id=aid, action='archive')
    with pytest.raises(lifecycle.IllegalTrigger):
        rig.do(A.set_state, actor=rig.admin, automation_id=aid, action='enable')
    assert rig.row(entities.Automation, aid).entity.state == 'ARCHIVED'
    assert [p['trigger'] for _, _, p in rig.events('automation.state_changed')] == [
        'enable_within_policy', 'archive']


def test_a_schedule_is_not_due_before_its_time_and_claims_nothing(rig, frozen):
    aid = rig.automation(trigger=EVERY)                          # enabled at iso(0), due iso(15)
    frozen(14)
    assert rig.do(A.fire_due, actor=rig.system, automation_id=aid) == {'runs': []}
    assert rig.row(entities.Automation, aid).entity.next_run_at == iso(15)
    assert rig.all(entities.AutomationRun) == []
    assert rig.events('automation.schedule_due') == []


def test_a_schedule_is_due_exactly_at_its_time_with_nothing_missed(rig, frozen):
    aid = rig.automation(trigger=EVERY)
    frozen(15)
    (run_id,) = rig.do(A.fire_due, actor=rig.system, automation_id=aid)['runs']
    assert rig.run(run_id).rationale['schedule'] == {
        'every': '15m', 'due_at': iso(15), 'missed': 0}
    assert rig.row(entities.Automation, aid).entity.next_run_at == iso(30)


def test_simulate_stops_at_its_limit_and_says_how_many_it_examined(rig):
    aid = rig.automation(enable=False)
    first = rig.seed()['seq']
    rig.seed()
    rig.seed()
    with rig.db.read() as conn:
        sim = A.simulate(conn, aid, now=iso(0), days=30, limit=1)
    assert (sim['examined'], [h['seq'] for h in sim['matched']]) == (1, [first])


def test_a_re_delivered_event_claims_its_run_once(rig):
    rig.automation()
    m = rig.seed()
    (run_id,) = rig.react(m['seq'])['runs']
    assert rig.react(m['seq']) == {'runs': [], 'settled': None}
    assert [r.id for r in rig.all(entities.AutomationRun)] == [run_id]
    assert len(rig.made()) == 1
