"""Missions that only a person can move are in Attention, and leave it with that state: a
rejecting review, Stop, the emergency stop and a spent replan budget."""
import pytest

from archeus.cli.tui import screens as SC
from archeus.core.application import attention, executions
from archeus.node.local import LocalNode
from v1.integration.test_execution import Rig
from v1.integration.test_routing import task
from v1.integration.test_skeleton import Core


@pytest.fixture
def x(db):
    rig = Rig(db)
    yield rig
    rig.cleanup()
    LocalNode.clear_estop()


def _mine(db, mid):
    with db.read() as conn:
        return [(i['reason_code'], i['state']) for i in attention.attention(conn)['items']
                if i['kind'] == 'mission' and i['mission_id'] == mid]


def test_a_rejecting_review_waits_on_the_person(archeus_home):
    core = Core()
    try:
        mid = core.mission()
        core.reviewer.verdicts[mid] = 'reject'
        core.engine.run(mid)
        assert _mine(core.db, mid) == [('review_rejected', 'REVIEWING')]
        core.do(core.work.record_review, mission_id=mid, verdict='accept', reviewer='user')
        assert _mine(core.db, mid) == []
    finally:
        core.close()


def test_a_stopped_mission_is_listed_until_it_is_resumed(x):
    mid = x.ready_approved(task('t1', 'write_repo'))
    assert _mine(x.db, mid) == []
    x.do(executions.stop_mission, who=x.user, missions=x.missions, mission_id=mid)
    assert _mine(x.db, mid) == [('stopped', 'BLOCKED')]
    x.do(x.missions.resume, who=x.user, mission_id=mid)
    assert _mine(x.db, mid) == []


def test_stopping_the_one_execution_lists_its_mission_too(x):
    mid = x.ready_approved(task('t1', 'write_repo'))
    if x.exe(mission_id=mid) is None:
        x.drive(mid, lambda: x.exe(mission_id=mid))
    x.do(executions.stop_execution, who=x.user, missions=x.missions,
         execution_id=x.exe(mission_id=mid).id)
    assert _mine(x.db, mid) == [('stopped', 'BLOCKED')]


def test_the_emergency_stop_is_said_as_such(x):
    mid = x.ready_approved(task('t1', 'write_repo'))
    x.drive(mid, lambda: x.exe(mission_id=mid)) if x.exe(mission_id=mid) is None else None
    x.do(executions.estop, who=x.user, missions=x.missions)
    assert _mine(x.db, mid) == [('estopped', 'BLOCKED')]
    x.do(x.missions.cancel, who=x.user, mission_id=mid)
    assert _mine(x.db, mid) == []


def test_a_spent_replan_budget_is_listed(archeus_home):
    core = Core(scenarios={'work': [{'exit': 3}]})
    try:
        mid = core.mission(max_replans=0)
        core.engine.run(mid)
        assert _mine(core.db, mid) == [('replans_spent', 'BLOCKED')]
        core.do(core.missions.resume, mission_id=mid)
        assert _mine(core.db, mid) == []
    finally:
        core.close()


@pytest.mark.parametrize('code', ['review_rejected', 'stopped', 'estopped', 'replans_spent'])
def test_the_terminal_names_each_wait(code):
    assert SC.ATTENTION_REASON['mission.' + code]
