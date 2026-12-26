"""A rejected action ends its execution: the mission must advance (p11-design-gate §8.3)."""
from archeus.core.application import commands, executions as X
from archeus.core.domain import entities
from archeus.core.policy.engine import PolicyEngine

from v1.unit.test_gaps_core_application_executions import _row, _world


def test_a_rejected_action_lets_its_mission_leave_executing():
    db, user, system, k = _world('AWAITING_APPROVAL', process_seq=1, max_attempts=1,
                                 approval_state='EXPIRED')
    try:
        db.writer.execute(X.approval_answered, {'actor': system, 'execution_id': k['eid']})
        assert _row(db, entities.Task, k['tid']).entity.failure_class == 'rejected'
        missions = commands.Missions(policy=PolicyEngine())
        db.writer.execute(lambda tx, **_: missions.advance(
            tx, actor=system, mission_id=k['mid']), {})
        assert _row(db, entities.Mission, k['mid']).entity.state != 'EXECUTING'
    finally:
        db.close()
