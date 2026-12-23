"""Owner Q444: a person cancels one task of a plan. The command, its refusals, what
follows it (dependents, approvals, a paused execution), and the step-up over HTTP."""
import pytest

from archeus.core.application import authorization, errors, lifecycle
from archeus.core.application.attention import attention
from archeus.core.domain import entities
from archeus.node.local import LocalNode

from v1.integration.test_execution import DONE, TOOL, Rig, ended
from v1.integration.test_policy import task


@pytest.fixture
def x(db):
    rig = Rig(db)
    yield rig
    rig.cleanup()
    LocalNode.clear_estop()


def cancel(x, mid, key='t1', who=None, **kw):
    return x.do(x.work.cancel_task, who=who or x.user, task_id=x.task_of(mid, key).id, **kw)


def chain():
    return (task('t1', 'read'), task('t2', 'read', depends_on=['t1']),
            task('t3', 'read', depends_on=['t2']), task('t4', 'read'))


def move(x, cls, entity_id, trigger):
    def run(tx, **_):
        lifecycle.fire(tx, cls, entity_id, trigger, actor=x.system, reason='test')
        return {}
    x.db.writer.execute(run, {})


def test_a_ready_task_is_cancelled_with_the_reason_and_actor_recorded(x):
    mid = x.ready(*chain())
    out = cancel(x, mid, reason='not needed')
    assert out == {'task_id': x.task_of(mid).id, 'state': 'CANCELLED'}
    ev = [e for e in x.events('task.state_changed') if e['payload']['to'] == 'CANCELLED']
    (ev,) = ev
    assert 'not needed' in ev['payload']['reason'] and ev['actor']['id'] == x.user.id
    # Q438's cascade is kept: what depends on it is cancelled when the mission next runs
    x.do(x.work.ready_tasks, mission_id=mid)
    assert [x.task_of(mid, k).state for k in ('t2', 't3', 't4')] == [
        'CANCELLED', 'CANCELLED', 'READY']


def test_a_stale_version_is_refused(x):
    mid = x.ready(*chain())
    with pytest.raises(errors.VersionConflict):
        cancel(x, mid, expected_version=999)
    assert x.task_of(mid).state == 'READY'


def test_only_a_user_device_cancels_a_task(x):
    mid = x.ready(*chain())
    with pytest.raises(authorization.NotPermitted):
        cancel(x, mid, who=x.system)
    assert x.task_of(mid).state == 'READY'


@pytest.mark.parametrize('path, says', [
    ((), 'stop its execution first'),
    (('execution_succeeded',), 'being verified'),
    (('execution_succeeded', 'checks_passed'), 'already succeeded'),
])
def test_a_task_that_cannot_be_cancelled_is_refused_and_says_why(x, path, says):
    mid = x.ready(*chain())
    x.do(x.work.dispatch_task, task_id=x.task_of(mid).id)
    for trigger in path:
        move(x, entities.Task, x.task_of(mid).id, trigger)
    before = x.task_of(mid).state
    with pytest.raises(lifecycle.GuardFailed, match=says):
        cancel(x, mid)
    assert x.task_of(mid).state == before


def test_a_task_of_an_ended_mission_is_refused(x):
    mid = x.ready(*chain())
    x.do(x.missions.pause, who=x.user, mission_id=mid)
    x.do(x.missions.cancel, who=x.user, mission_id=mid)
    with pytest.raises(lifecycle.GuardFailed, match='mission has ended'):
        cancel(x, mid)
    assert x.task_of(mid).state == 'READY'


def test_a_task_of_a_superseded_plan_is_refused(x):
    mid = x.mission()
    x.rule('USER', 'read', 'ASK')
    x.propose(mid, task('t1', 'read'))
    old = x.task_of(mid).id
    x.do(x.missions.request_changes, who=x.user, mission_id=mid, reason='again')
    x.propose(mid, task('t1', 'read'))
    with pytest.raises(lifecycle.GuardFailed, match='not in force'):
        x.do(x.work.cancel_task, who=x.user, task_id=old)


def test_only_the_cancelled_tasks_approval_is_withdrawn_and_attention_still_says_so(x):
    mid = x.ready(task('t1', 'write_repo'), task('t2', 'read'))
    x.rule('USER', 'write_repo', 'ASK')            # the policy moved: t1 asks at dispatch
    x.do(x.work.dispatch_task, task_id=x.task_of(mid).id)
    a = x.pending(mid)
    assert a.task_id == x.task_of(mid).id and x.m(mid).state == 'BLOCKED'
    cancel(x, mid)
    assert [r.state for r in x.all(entities.Approval, mission_id=mid) if r.id == a.id] == [
        'REJECTED']
    with x.db.read() as r:
        said = [i for i in attention(r)['items'] if i['mission_id'] == mid]
    assert [i['reason_code'] for i in said] == ['task_cancelled'], said
    x.do(x.missions.resume, who=x.user, mission_id=mid)     # what the item tells them to do
    assert x.do(x.work.ready_tasks, mission_id=mid)['ready'] == []
    assert (x.m(mid).state, x.task_of(mid, 't2').state) == ('EXECUTING', 'READY')


def test_a_paused_execution_of_a_cancelled_task_never_resumes(x):
    x.scenarios['t1'] = [{'emit': {'type': 'working'}}, {'sleep': 0.6},
                         TOOL('Read', {'file_path': 'a.txt'}), {'sleep': 0.2}, DONE]
    mid = x.ready(task('t1', 'write_repo', 'read'), task('t2', 'read'))
    def t1_running():
        e = x.exe(task_id=x.task_of(mid).id)
        return e if e is not None and e.state == 'RUNNING' else None

    e = x.drive(mid, t1_running)
    x.do(x.missions.pause, who=x.user, mission_id=mid)
    x.drive(mid, lambda: x.state(e.id).state == 'PAUSED' and e.id not in x.manager._procs)
    with pytest.raises(lifecycle.GuardFailed, match='stop its execution first'):
        cancel(x, mid)                             # D7: a paused execution's task is RUNNING
    move(x, entities.Task, e.task_id, 'pause')     # the PAUSED -> cancel edge itself
    cancel(x, mid)
    x.do(x.missions.resume, who=x.user, mission_id=mid)
    x.drive(mid, ended(x, e.id))
    e = x.state(e.id)
    assert (e.state, e.process_seq) == ('ENDED_KILLED', 1)
    assert x.task_of(mid).state == 'CANCELLED'


def test_a_task_cancelled_before_the_plan_is_approved_leaves_the_approval_usable(x):
    x.rule('USER', 'read', 'ASK')
    mid = x.mission()
    x.propose(mid, task('t1', 'read'), task('t2', 'read'))
    cancel(x, mid)
    x.decide(x.pending(mid))                       # only a task's own approvals are withdrawn
    x.do(x.missions.fire, mission_id=mid, trigger='dispatch', reason='go')
    assert x.do(x.work.ready_tasks, mission_id=mid)['ready'] == [x.task_of(mid, 't2').id]
