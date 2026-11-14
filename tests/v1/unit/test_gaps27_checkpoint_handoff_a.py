"""T-1769 probes for `archeus/core/execution/checkpoint.py`, the branches the
existing checkpoint and handoff tests do not pin (tests/v1/unit/test_session_units.py,
test_gaps13_core_execution_checkpoint_a.py, test_gaps_core_execution_checkpoint.py
and test_gaps_core_execution_handoff.py already cover the rest of both modules).

Probe -> source line it leans on:
- test_trigger_of_reads_the_stop_reason_only_for_a_killed_or_handed_off_end:
  checkpoint.py:39-45 (the state gates before `_TRIGGER` and the `pause` arm).
- test_a_hand_off_with_no_stop_reason_is_a_pressure_one: checkpoint.py:41-42
  (`_TRIGGER.get(e.stop_reason, 'pressure')` with `stop_reason` None).
- test_the_steps_follow_the_plan_order_past_nine_tasks: checkpoint.py:86-88
  (`sorted(rows.where(...), key=lambda r: r.entity.key)`; keys are `t1`..`tN`
  from planner.py:268). Strict xfail: the sort is by key string, so `t10`/`t11`
  list before `t2`.

handoff.py: no probe here. Every branch of `continue_task` that a probe could
reach (mission gate, plan gate, P9 outcomes, router refusals, decided_by binding,
refusal audit) is already pinned by test_gaps_core_execution_handoff.py.
"""

import pytest

from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.core.execution import checkpoint
from archeus.infra.db import Database, rows


def _e(state, stop_reason=None):
    return entities.Execution(id=ids.new_id('execution'), task_id=ids.new_id('task'),
                              mission_id=ids.new_id('mission'), state=state,
                              stop_reason=stop_reason, process_seq=1)


@pytest.mark.parametrize('state, stop, want', [
    ('ENDED_ERROR', 'pause_timeout', 'failure'),
    ('ENDED_KILLED', 'pressure', 'failure'),
    ('ENDED_OK', 'pressure', 'task_boundary'),
    ('ENDED_KILLED', 'pause_timeout', 'pause'),
], ids=['error-ignores-pause', 'killed-pressure', 'ok-ignores-stop', 'killed-pause'])
def test_trigger_of_reads_the_stop_reason_only_for_a_killed_or_handed_off_end(state, stop, want):
    assert checkpoint.trigger_of(_e(state, stop)) == want


def test_a_hand_off_with_no_stop_reason_is_a_pressure_one():
    assert checkpoint.trigger_of(_e('ENDED_HANDOFF', None)) == 'pressure'


def _seed(tx, *, actor, rows_):
    for r in rows_:
        tx.insert(r, actor=actor)
    mission = next(r for r in rows_ if isinstance(r, entities.Mission))
    tx.append(new_event('mission.created', Ref('mission', mission.id), actor,
                        payload={'title': mission.title}, workspace=ids.GLOBAL_WORKSPACE,
                        project=mission.project_id))


def _derive_for(tx, *, actor, eid):
    e = rows.get(tx.conn, entities.Execution, eid).entity
    return checkpoint.derive(tx, actor=actor, execution=e, facts=None, context_package_id=None)


def test_the_steps_follow_the_plan_order_past_nine_tasks():
    """One approved plan of 11 PENDING tasks keyed `t1`..`t11` (the keys
    planner.py:268 gives) and one failed execution of the first. The steps must
    read in plan order, t1 to t11."""
    n = 11
    db = Database.open()
    try:
        who = Ref('system', ids.new_id('principal'))
        prj, mid, pid, eid = (ids.new_id(k) for k in ('project', 'mission', 'plan', 'execution'))
        tids = [ids.new_id('task') for _ in range(n)]
        rows_ = [entities.Project(id=prj, workspace_id=ids.GLOBAL_WORKSPACE, name='p'),
                 entities.Mission(id=mid, workspace_id=ids.GLOBAL_WORKSPACE, title='m',
                                  objective='o', state='EXECUTING', project_id=prj),
                 entities.Plan(id=pid, mission_id=mid, state='APPROVED', plan_version=1)]
        rows_ += [entities.Task(id=tid, plan_id=pid, mission_id=mid, key='t%d' % (i + 1),
                                title='Task %d' % (i + 1), kind='research', state='PENDING')
                  for i, tid in enumerate(tids)]
        rows_.append(entities.Execution(id=eid, task_id=tids[0], mission_id=mid, plan_id=pid,
                                        attempt=1, state='ENDED_ERROR', process_seq=1,
                                        exit_code=1))
        db.writer.execute(_seed, {'actor': who, 'rows_': rows_})
        db.writer.execute(_derive_for, {'actor': who, 'eid': eid})
        with db.read() as r:
            cp = checkpoint.of_execution(r, eid)
        assert cp.completed_steps == tuple('t%d Task %d: PENDING' % (i, i)
                                           for i in range(1, n + 1))
    finally:
        db.close()
