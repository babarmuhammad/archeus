"""T-1741: gap probes for `archeus/core/application/work.py` on branches that no
test pins (tests/v1/unit/test_gaps_core_application_work.py covers the T-712
refusals, the edit_plan checks and the review/verification verdict checks).

Probes, highest risk first:
1. work.py:302-303 ready_tasks refused outside EXECUTING: no task becomes READY.
2. work.py:422-423 record_task_verification refused unless the task is VERIFYING:
   no Verification row, no verification.created event.
3. work.py:443-444 verify_mission refused unless the mission is VERIFYING.
4. work.py:464-465 record_review refused unless the mission is REVIEWING: no Review
   row, no review.requested event.
5. work.py:429-435 + executions.py:700-702 a FAILED verification with attempts left
   retries: the task goes back to READY and its next dispatch is attempt 2.
6. work.py:433-435 + executions.py:703-705 the same loop ends: after max_attempts
   charged executions a FAILED verification makes the task FAILED
   (failure_class 'verification'), and no third execution is ever created.
7. work.py:190-199 propose_plan writes exactly one plan.created and one task.created
   per task, with the task keys and the plan id in the payloads.
8. work.py:172 + 176-178 the stored task rows carry the planner's contract, the
   plan and mission ids, and the serialisation edge Core added (depends_on).
9. work.py:176-178 a plan spec cannot set a task row's state or failure_class: those
   keys are not part of the dispatch contract, so the row starts PENDING.
10. work.py:347-350 a blocked route with unblock_at but no breaker candidate is not
    a breaker wait: the task and its mission become BLOCKED, nothing executes.

Nothing here spawns a process, opens a socket or touches the real home: the
database is the per-test ARCHEUS_HOME from tests/v1/conftest.py (autouse), and the
router is a stub that returns a RouteDecision. The rig is copied in shape from
tests/v1/unit/test_gaps_core_application_work.py so each probe reads on its own.
"""

import pytest

from archeus.core import ports
from archeus.core.application import commands, lifecycle, queries, work
from archeus.core.domain import entities, ids
from archeus.core.domain.values import Ref
from archeus.core.policy.engine import PolicyEngine
from archeus.infra.db import Database, rows

AUTO = {'text': 'the result passes its automatic check', 'check': 'automatic'}
ACCEPT = [{'text': 'it is done', 'check': 'automatic'}]


def task(key, *classes, **kw):
    return dict({'key': key, 'title': 'Task %s' % key, 'kind': 'code_change',
                 'action_classes': list(classes), 'acceptance': ACCEPT}, **kw)


class BlockedRouter:
    """A router that finds no eligible resource, with an unblock time but no breaker."""

    def route(self, subject, now, **_context):
        return entities.RouteDecision(
            id=ids.new_id('route_decision'), subject=subject, selected=None,
            decided_by='router', result='blocked', explanation='no account is eligible',
            unblock_at='2099-01-01T00:00:00Z')


class Rig:
    def __init__(self, db, router=None):
        reg = lambda kind, scopes: Ref(kind, db.writer.execute(  # noqa: E731
            commands.register_principal, {'kind': kind, 'scopes': scopes})['id'])
        self.db = db
        self.system = reg('system', ('system',))
        self.user = reg('user_device', ('observe', 'control', 'approve', 'admin'))
        self.policy = PolicyEngine()
        self.missions = commands.Missions(policy=self.policy)
        self.router = router or ports.FixedCandidateRouter('fake')
        self.work = work.Work(missions=self.missions, router=self.router)

    def do(self, command, who=None, **kw):
        return self.db.writer.execute(command, dict(kw, actor=who or self.system))

    def all(self, cls, **eq):
        with self.db.read() as r:
            return [x.entity for x in rows.where(r, cls, **eq)]

    def one(self, cls, **eq):
        got = self.all(cls, **eq)
        assert len(got) == 1, got
        return got[0]

    def m(self, mid):
        with self.db.read() as r:
            return rows.get(r, entities.Mission, mid).entity

    def events(self, type_):
        with self.db.read() as r:
            return [e for e in queries.events(r) if e['type'] == type_]

    def task(self, mid, key='t1'):
        return self.one(entities.Task, mission_id=mid, key=key)

    def mission(self, **kw):
        mid = self.do(commands.create_mission, who=self.user, title='M', objective='o',
                      success_criteria=[AUTO], **kw)['id']
        for trig in ('start', 'understood'):
            self.do(self.missions.fire, mission_id=mid, trigger=trig, reason='test')
        self.do(self.missions.context_ready, mission_id=mid)
        return mid

    def propose(self, mid, *tasks_):
        return self.do(self.work.propose_plan, mission_id=mid,
                       context_package_id=self.m(mid).context_package_id,
                       plan={'summary': 'test plan', 'tasks': list(tasks_),
                             'success_criteria': [AUTO]})

    def executing(self, mid):
        """APPROVED -> EXECUTING with every ready task READY."""
        self.do(self.missions.fire, mission_id=mid, trigger='dispatch', reason='go')
        return self.do(self.work.ready_tasks, mission_id=mid)

    def spawn_and_end(self, mid, key='t1', ok=True):
        out = self.do(self.work.dispatch_task, task_id=self.task(mid, key).id)
        self.do(self.work.record_spawn, execution_id=out['execution_id'], pid=4242,
                create_time=1.0)
        self.do(self.work.record_exit, execution_id=out['execution_id'],
                exit_reason='ok' if ok else 'error', exit_code=0 if ok else 1)
        return out

    def verifying_task(self, mid, key='t1'):
        self.executing(mid)
        self.spawn_and_end(mid, key)
        assert self.task(mid, key).state == 'VERIFYING', self.task(mid, key)

    def verifying_mission(self, mid, key='t1'):
        self.verifying_task(mid, key)
        self.do(self.work.record_task_verification, task_id=self.task(mid, key).id,
                verdict='PASSED', verifier='code',
                criteria=[{'index': 0, 'text': 'it is done', 'check': 'automatic',
                           'result': 'satisfied'}])
        self.do(self.missions.advance, mission_id=mid)
        assert self.m(mid).state == 'VERIFYING', self.m(mid)


@pytest.fixture
def db(archeus_home):
    d = Database.open()
    yield d
    d.close()


@pytest.fixture
def r(db):
    return Rig(db)


def test_ready_tasks_is_refused_before_execution_and_moves_nothing(r):
    """work.py:302-303 `_require('mission', m, ('EXECUTING',), 'ready_tasks')`. A
    task made READY while the mission is still APPROVED would let dispatch run it
    before the person's go."""
    mid = r.mission()
    r.propose(mid, task('t1', 'read'))
    assert r.m(mid).state == 'APPROVED'
    with pytest.raises(lifecycle.IllegalTrigger, match='ready_tasks'):
        r.do(r.work.ready_tasks, mission_id=mid)
    assert r.task(mid).state == 'PENDING'


def test_a_task_not_in_verifying_takes_no_verification(r):
    """work.py:422-423 `_require('task', t, ('VERIFYING',), 'record_task_verification')`.
    A verdict on a READY task would write a Verification row and a
    verification.created event for work that never ran."""
    mid = r.mission()
    r.propose(mid, task('t1', 'read'))
    r.executing(mid)
    assert r.task(mid).state == 'READY'
    with pytest.raises(lifecycle.IllegalTrigger, match='record_task_verification'):
        r.do(r.work.record_task_verification, task_id=r.task(mid).id, verdict='PASSED',
             verifier='code')
    assert r.all(entities.Verification) == []
    assert r.events('verification.created') == []


def test_a_mission_not_in_verifying_takes_no_automatic_verdict(r):
    """work.py:443-444 `_require('mission', m, ('VERIFYING',), 'verify_mission')`. A
    verdict set recorded while the mission is still EXECUTING would count toward
    the criteria before any task has finished."""
    mid = r.mission()
    r.propose(mid, task('t1', 'read'))
    r.executing(mid)
    with pytest.raises(lifecycle.IllegalTrigger, match='verify_mission'):
        r.do(r.work.verify_mission, mission_id=mid,
             verdicts=[{'criterion': 0, 'verdict': 'PASSED', 'verifier': 'code'}])
    assert r.all(entities.Verification) == []
    assert r.m(mid).state == 'EXECUTING'


def test_a_review_outside_reviewing_records_no_review_and_no_event(r):
    """work.py:464-465 `_require('mission', m, ('REVIEWING',), 'record_review')`.
    Review is not verification (work.py:461-462): a mission still VERIFYING must
    not get an accepted review, which would complete it."""
    mid = r.mission()
    r.propose(mid, task('t1', 'read'))
    r.verifying_mission(mid)
    with pytest.raises(lifecycle.IllegalTrigger, match='record_review'):
        r.do(r.work.record_review, mission_id=mid, verdict='accept', reviewer='human')
    assert r.all(entities.Review) == []
    assert r.events('review.requested') == []
    assert r.m(mid).state == 'VERIFYING'


def test_a_failed_verification_retries_while_attempts_remain(r):
    """work.py:429-435 and executions.py:700-702: a FAILED verdict on attempt 1 of 2
    sends the task back to READY (checks_failed_retry), and the next dispatch is a
    new execution, attempt 2, that runs under the same plan."""
    mid = r.mission()
    r.propose(mid, task('t1', 'read'))
    r.verifying_task(mid)
    out = r.do(r.work.record_task_verification, task_id=r.task(mid).id, verdict='FAILED',
               verifier='code')
    assert out['state'] == 'READY'
    assert len(r.events('verification.created')) == 1
    again = r.do(r.work.dispatch_task, task_id=r.task(mid).id)
    assert again['attempt'] == 2
    assert len(r.all(entities.Execution, task_id=r.task(mid).id)) == 2


def test_a_failed_verification_ends_in_failed_once_attempts_are_spent(r):
    """executions.py:700 `if used < t.max_attempts` (the retry loop's bound) and
    executions.py:703-705 the final edge. With max_attempts=2, two charged executions
    end the loop: the second FAILED verdict fails the task with failure_class
    'verification' and no third execution is created."""
    mid = r.mission()
    r.propose(mid, task('t1', 'read', max_attempts=2))
    r.verifying_task(mid)
    r.do(r.work.record_task_verification, task_id=r.task(mid).id, verdict='FAILED',
         verifier='code')
    r.spawn_and_end(mid)
    assert r.task(mid).state == 'VERIFYING', r.task(mid)
    out = r.do(r.work.record_task_verification, task_id=r.task(mid).id, verdict='FAILED',
               verifier='code')
    assert out['state'] == 'FAILED'
    assert r.task(mid).failure_class == 'verification'
    assert len(r.all(entities.Execution, task_id=r.task(mid).id)) == 2
    assert len(r.events('verification.created')) == 2


def test_one_plan_event_and_one_task_event_per_task_are_written(r):
    """work.py:190-199 writes `plan.created` once with the task count, then one
    `task.created` per task row, keyed by the planner's label and carrying the plan
    id. A dropped or doubled event here breaks the audit trail of the plan."""
    mid = r.mission()
    out = r.propose(mid, task('t1', 'read'), task('t2', 'read', depends_on=['t1']))
    plan_events = r.events('plan.created')
    assert len(plan_events) == 1
    assert plan_events[0]['payload']['tasks'] == 2
    assert plan_events[0]['payload']['plan_version'] == 1
    task_events = r.events('task.created')
    assert sorted(e['payload']['key'] for e in task_events) == ['t1', 't2']
    assert {e['payload']['plan_id'] for e in task_events} == {out['plan_id']}


def test_stored_task_rows_carry_the_plan_contract_and_the_serialisation_edge(r):
    """work.py:172 `validate.serialise` adds `t2 -> t1` for two tasks that touch the
    same path with no path between them; work.py:176-178 copies the planner's
    contract into the row and sets plan_id and mission_id. The row must hold both,
    or dispatch would run t2 beside t1 on the same file."""
    mid = r.mission()
    out = r.propose(mid,
                    task('t1', touches=['src/a.py'], objective='write a'),
                    task('t2', touches=['src/a.py'], objective='write b'))
    t2 = r.one(entities.Task, mission_id=mid, key='t2')
    assert t2.plan_id == out['plan_id']
    assert t2.mission_id == mid
    assert t2.objective == 'write b'
    assert t2.depends_on == ('t1',)
    plan = r.one(entities.Plan, mission_id=mid)
    assert [(s['task'], s['after']) for s in plan.serialised] == [('t2', 't1')]


def test_a_plan_spec_cannot_set_a_task_row_state_or_failure(r):
    """work.py:176-178 keeps only the keys `_TASK_CONTRACT` names (the frozen dispatch
    contract, minus plan_id and mission_id). `state` and `failure_class` are not in
    it, so a planner's spec cannot start a task SUCCEEDED or pre-fail it: the row is
    born PENDING with no failure class."""
    mid = r.mission()
    r.propose(mid, task('t1', state='SUCCEEDED', failure_class='human'))
    t1 = r.task(mid)
    assert t1.state == 'PENDING'
    assert t1.failure_class is None


def test_a_blocked_route_without_a_breaker_blocks_the_task_and_mission(db):
    """work.py:347-350 takes the early return only when the blocked route has
    `unblock_at` AND a breaker candidate. Here there is an unblock time and no
    breaker candidate, so the task must fall through to BLOCKED (work.py:363-368):
    it is not left READY for a retry it does not have, and no execution is created."""
    r = Rig(db, router=BlockedRouter())
    mid = r.mission()
    r.propose(mid, task('t1', 'read'))
    r.executing(mid)
    out = r.do(r.work.dispatch_task, task_id=r.task(mid).id)
    assert out['state'] == 'BLOCKED'
    assert out['execution_id'] is None
    assert r.task(mid).state == 'BLOCKED'
    assert r.m(mid).state == 'BLOCKED'
    assert r.all(entities.Execution, task_id=r.task(mid).id) == []
