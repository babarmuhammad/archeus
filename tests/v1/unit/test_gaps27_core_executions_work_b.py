"""T-2166: gap probes for archeus/core/application/executions.py (work.py: no defect reached
by a real caller, see the last paragraph). A real database under the test's ARCHEUS_HOME,
the same rig as test_gaps19_application_executions_a.py. Nothing is faked; each probe is
reached through a command the manager or a transport calls.

- test_adopting_a_finished_execution_is_refused_and_writes_no_adoption: executions.py:1221-1228 (xfail: adopted writes execution.adopted for an ENDED_KILLED execution)
- test_a_paused_at_boundary_end_keeps_the_usage_it_reported: executions.py:568-572 (xfail: halted_at_boundary drops the usage the manager reports, manager.py:805-812)
- test_an_end_that_halts_for_approval_keeps_the_usage_it_reported: executions.py:559-567 (xfail: the approval-wait branch drops the usage the manager reports)
- test_stop_refuses_a_finished_abandoned_or_lost_execution_and_moves_nothing: executions.py:719-733 (pin)
- test_pause_work_asks_only_the_running_executions_to_halt: executions.py:802-810 (pin)

Not probed: executions.py:724, 727, 830 and work.py:399-411 raise ValueError with a
caller value in the text, but every production caller passes a constant or an internal value,
so no real caller can send the bad input (house rule). work.py:392 record_exit has no production caller.
"""

import pytest

from archeus.core.application import executions as X
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.infra.db import Database, rows

ACC = ids.new_id('account')


def _seed(states):
    """One mission EXECUTING with a RUNNING task and one execution per entry of *states*."""
    db = Database.open()
    who = Ref('user_device', ids.new_id('principal'))
    mid, pid, tid = (ids.new_id(k) for k in ('mission', 'plan', 'task'))
    eids = []

    def run(tx, **_):
        tx.insert(entities.Mission(id=mid, workspace_id=ids.GLOBAL_WORKSPACE, title='M',
                                   objective='o', state='EXECUTING'), actor=who)
        tx.insert(entities.Plan(id=pid, mission_id=mid, state='APPROVED'), actor=who)
        tx.insert(entities.Task(id=tid, plan_id=pid, mission_id=mid, key='t', title='T',
                                kind='code_change', state='RUNNING', max_attempts=9),
                  actor=who)
        for n, state in enumerate(states, 1):
            eid = ids.new_id('execution')
            eids.append(eid)
            tx.insert(entities.Execution(id=eid, task_id=tid, mission_id=mid, plan_id=pid,
                                         attempt=n, state=state, harness_id='fake',
                                         account_id=ACC), actor=who)
        tx.append(new_event('mission.updated', Ref('mission', mid), who, payload={},
                            workspace=ids.GLOBAL_WORKSPACE))

    db.writer.execute(run, {})
    return db, who, mid, eids


def _get(db, eid):
    with db.read() as r:
        return rows.get(r, entities.Execution, eid).entity


def _usage_of(db, eid):
    return _get(db, eid).usage or {}


@pytest.mark.xfail(strict=True, reason=(
    'executions.py:1221-1228 adopted() on a finished execution writes execution.adopted '
    'for a pid that is no longer running and returns ENDED_KILLED instead of refusing '
    '(only LOST takes an edge; every other command refuses an absent edge)'))
def test_adopting_a_finished_execution_is_refused_and_writes_no_adoption():
    db, who, mid, (eid,) = _seed(['ENDED_KILLED'])
    try:
        def run(tx, **_):
            return X.adopted(tx, actor=who, execution_id=eid, pid=42, offset=0)
        with pytest.raises(X.lifecycle.IllegalTrigger):
            db.writer.execute(run, {})
        assert _get(db, eid).state == 'ENDED_KILLED'
    finally:
        db.close()


@pytest.mark.xfail(strict=True, reason=(
    'executions.py:568-572 PAUSING -> PAUSED (halted_at_boundary) drops the usage the process '
    'reported at its end (manager.py:805-812 passes it); record_end neither stores nor ledgers it'))
def test_a_paused_at_boundary_end_keeps_the_usage_it_reported():
    db, who, mid, (eid,) = _seed(['PAUSING'])
    try:
        def run(tx, **_):
            return X.record_end(tx, actor=who, execution_id=eid, exit_code=0, halted=True,
                                usage={'tokens_in': 120, 'tokens_out': 9})
        db.writer.execute(run, {})
        assert _get(db, eid).state == 'PAUSED'
        assert _usage_of(db, eid).get('tokens_in') == 120
    finally:
        db.close()


@pytest.mark.xfail(strict=True, reason=(
    'executions.py:559-567 AWAITING_APPROVAL end (the hook halted it for an approval) drops the '
    'usage the process reported at its end (manager.py:805-812 passes it); only adapter_state and pid are written'))
def test_an_end_that_halts_for_approval_keeps_the_usage_it_reported():
    db, who, mid, (eid,) = _seed(['AWAITING_APPROVAL'])
    try:
        def run(tx, **_):
            return X.record_end(tx, actor=who, execution_id=eid, exit_code=0,
                                usage={'tokens_in': 120, 'tokens_out': 9})
        db.writer.execute(run, {})
        assert _get(db, eid).state == 'AWAITING_APPROVAL'
        assert _usage_of(db, eid).get('tokens_in') == 120
    finally:
        db.close()


@pytest.mark.parametrize('state', ['ENDED_OK', 'ENDED_KILLED', 'ABANDONED', 'LOST'])
def test_stop_refuses_a_finished_abandoned_or_lost_execution_and_moves_nothing(state):
    """A stop of an execution that has no live process and no stop edge is refused; a finished
    execution cannot be stopped again or restarted through it."""
    db, who, mid, (eid,) = _seed([state])
    try:
        def run(tx, **_):
            return X.stop(tx, actor=who, execution_id=eid, reason='stopped by the user')
        with pytest.raises(X.lifecycle.IllegalTrigger):
            db.writer.execute(run, {})
        assert _get(db, eid).state == state
    finally:
        db.close()


def test_pause_work_asks_only_the_running_executions_to_halt():
    db, who, mid, (running, ended, paused) = _seed(['RUNNING', 'ENDED_OK', 'PAUSED'])
    try:
        def run(tx, **_):
            return X.pause_work(tx, actor=who, mission_id=mid)
        out = db.writer.execute(run, {})
        assert out == {'pausing': [running]}
        assert _get(db, running).state == 'PAUSING'
        assert _get(db, ended).state == 'ENDED_OK'
        assert _get(db, paused).state == 'PAUSED'
    finally:
        db.close()
