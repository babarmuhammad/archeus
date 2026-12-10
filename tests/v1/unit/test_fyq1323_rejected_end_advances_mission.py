"""A rejected action ends its execution: the mission must advance (p11-design-gate §8.3)."""
import pytest

from archeus.core.application import commands, executions as X
from archeus.core.domain import entities
from archeus.core.policy.engine import PolicyEngine

from v1.unit.test_gaps_core_application_executions import _row, _world


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: _respond (executions.py:706-709) fails the task with failure_class "human", which '
    'guards.NOT_RETRYABLE excludes from task_failed_retryable, so the mission stays EXECUTING '
    'with no Attention item. p11-design-gate §8.3 says failure_class "rejected" and P3/P8 advance. '
    'Pinned to "human" by test_execution.py E28 and test_gaps_core_application_executions.py:148, '
    'and "rejected" is not in entities.TASK_FAILURE_CLASSES. Recommendation: add "rejected" to '
    'TASK_FAILURE_CLASSES, write it in _respond, and leave "rejected" out of NOT_RETRYABLE; '
    'update those two pins in the same change.'))
def test_a_rejected_action_lets_its_mission_leave_executing():
    db, user, system, k = _world('AWAITING_APPROVAL', process_seq=1, max_attempts=1,
                                 approval_state='EXPIRED')
    try:
        db.writer.execute(X.approval_answered, {'actor': system, 'execution_id': k['eid']})
        missions = commands.Missions(policy=PolicyEngine())
        db.writer.execute(lambda tx, **_: missions.advance(
            tx, actor=system, mission_id=k['mid']), {})
        assert _row(db, entities.Mission, k['mid']).entity.state != 'EXECUTING'
    finally:
        db.close()
