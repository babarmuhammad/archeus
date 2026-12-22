"""Gap probes for verification.py record tail, settle_task, uncovered and task_branch.
Env serves rows by (class, id) and stands in for tx; lifecycle.load, _fire and the
helpers are patched. No database, git, network or subprocess; each test names its branch."""

from types import SimpleNamespace as NS

import pytest

from archeus.core.application import verification
from archeus.core.domain import entities
from archeus.core.domain.values import Ref

VERDICT_TARGET = {'all_checks_pass': 'PASSED', 'a_check_fails': 'FAILED',
                  'verifier_crashed': 'ERROR'}


class Env:
    conn = None

    def __init__(self):
        self.rows, self.in_force = {}, {'m1': 'plan1'}
        self.fire, self.charged, self.notes = [], [], []

    def add(self, cls, ent):
        self.rows[(cls, ent.id)] = ent

    def where(self, cls, **eq):
        return [NS(entity=e) for (c, _), e in self.rows.items()
                if c is cls and all(getattr(e, k) == v for k, v in eq.items())]


def _ok(name='unit'):
    return {'name': name, 'kind': 'command', 'result': 'pass', 'detail': ''}


def _bad(name, result, detail=''):
    return {'name': name, 'kind': 'command', 'result': result, 'detail': detail}


@pytest.fixture
def env(monkeypatch):
    e = Env()

    def fire(tx, cls, eid, trigger, actor, reason, fields=None, machine=None, facts=None):
        e.fire.append(NS(cls=cls, trigger=trigger, reason=reason, fields=fields))
        ent = e.rows[(cls, eid)]
        ent.state = VERDICT_TARGET[trigger] if cls is entities.Verification else 'SUCCEEDED'
        return NS(entity=ent)

    def charged(tx, actor, t, retry, final, kind, reason):
        e.charged.append(NS(retry=retry, final=final, kind=kind, reason=reason))
        t.state = 'PENDING'
        return NS(entity=t)

    def note(tx, *, actor, mission_id, head, base=None):
        e.notes.append(NS(mission_id=mission_id, head=head))

    monkeypatch.setattr(verification, '_mission_branch', lambda mission_id: 'mb1')
    monkeypatch.setattr(verification, 'active_plan',
                        lambda conn, mission_id: NS(entity=NS(id=e.in_force[mission_id])))
    monkeypatch.setattr(verification, 'verified_execution',
                        lambda conn, task: e.rows[(entities.Execution, task.verified_exec)])
    monkeypatch.setattr(verification.lifecycle, 'load',
                        lambda tx, cls, eid: NS(entity=e.rows[(cls, eid)]))
    monkeypatch.setattr(verification, '_fire', fire)
    monkeypatch.setattr(verification, 'charged_failure', charged)
    monkeypatch.setattr(verification, 'note_integration_head', note)

    e.add(entities.Mission, NS(id='m1', state='VERIFYING', held_from=None,
                               integration_head='h1', workspace_id='w1', project_id='p1'))
    e.add(entities.Task, NS(id='task1', key='k1', mission_id='m1', plan_id='plan1',
                            state='VERIFYING', acceptance=(), verified_exec='ex1'))
    e.add(entities.Execution, NS(id='ex1', branch='other'))
    return e


def _verif(vid='v1', subject=('mission', 'm1'), execution_id=None, state='RUNNING',
           revision='h1', criteria=()):
    return NS(id=vid, state=state, subject=Ref(*subject), plan_id='plan1',
              execution_id=execution_id, criteria=criteria, checks=(), errors=0, verifier='code',
              revision=revision)


def _record(env, checks=(), head=None):
    return verification.record(env, actor='a', missions=(), verification_id='v1',
                               checks=list(checks), head=head)


def test_record_refuses_moved_mission_and_stale_plan(env):
    # verification.py:262-270
    env.add(entities.Verification, _verif())
    env.rows[(entities.Mission, 'm1')].state = 'DONE'
    with pytest.raises(verification.Refused):
        _record(env, [_ok()])
    env.rows[(entities.Mission, 'm1')].state = 'VERIFYING'
    env.rows[(entities.Verification, 'v1')].revision = 'old'
    with pytest.raises(verification.Refused):
        _record(env, [_ok()])
    env.rows[(entities.Verification, 'v1')].revision = 'h1'
    env.in_force = {'m1': 'plan2'}
    with pytest.raises(verification.Refused):
        _record(env, [_ok()])
    assert env.fire == []


@pytest.mark.parametrize('checks, state, trigger, why', [
    ([_ok()], 'PASSED', 'all_checks_pass', 'unit: pass'),
    ([_ok(), _bad('lint', 'fail')], 'FAILED', 'a_check_fails', 'unit: pass; lint: fail'),
    ([_bad('boom', 'error', 'crashed')], 'ERROR', 'verifier_crashed', 'boom: error'),
    ([], 'ERROR', 'verifier_crashed', 'no checks'),
])
def test_record_trigger_and_why_text(env, checks, state, trigger, why):
    # verification.py:271-276
    env.add(entities.Verification, _verif())
    assert _record(env, checks) == {'verification_id': 'v1', 'state': state}
    assert env.fire[0].trigger == trigger
    assert env.fire[0].reason == 'verifier code: ' + why


@pytest.mark.parametrize('checks, error', [
    ([_bad('boom', 'error', 'crashed here')], 'crashed here'),
    ([], 'no outcome check could run'),
])
def test_record_error_detail_fallback(env, checks, error):
    # verification.py:277-280
    env.add(entities.Verification, _verif())
    _record(env, checks)
    assert env.fire[0].fields['errors'] == 1
    assert env.fire[0].fields['error'] == error


@pytest.mark.parametrize('subject, head, notes', [
    (('mission', 'm1'), 'h2', 1),
    (('mission', 'm1'), 'h1', 0),
    (('mission', 'm1'), None, 0),
    (('task', 'task1'), 'h2', 0),
])
def test_record_notes_moved_head_only_for_missions(env, subject, head, notes):
    # verification.py:283-284
    env.add(entities.Verification, _verif(
        subject=subject, execution_id='ex1' if subject[0] == 'task' else None))
    _record(env, [_ok()], head=head)
    assert len(env.notes) == notes


@pytest.mark.parametrize('checks, expected', [
    ([_ok()], {'verification_id': 'v1', 'state': 'PASSED', 'task_state': 'SUCCEEDED'}),
    ([_bad('boom', 'error', 'x')], {'verification_id': 'v1', 'state': 'ERROR'}),
])
def test_record_task_state_only_when_not_error(env, checks, expected):
    # verification.py:286-288
    env.add(entities.Verification, _verif(subject=('task', 'task1'), execution_id='ex1'))
    assert _record(env, checks) == expected


def test_settle_task_noop_outside_verifying(env):
    # verification.py:296-298
    env.rows[(entities.Task, 'task1')].state = 'RUNNING'
    assert verification.settle_task(env, actor='a', task_id='task1') == {
        'state': 'RUNNING', 'changed': False}
    assert env.fire == [] and env.charged == []


def test_settle_task_failed_charges_retry(env):
    # verification.py:299-308; v0 (another execution's FAILED row) is not charged
    env.add(entities.Verification, _verif('v0', ('task', 'task1'), 'ex0', 'FAILED'))
    env.add(entities.Verification, _verif('v1', ('task', 'task1'), 'ex1', 'FAILED'))
    assert verification.settle_task(env, actor='a', task_id='task1') == {
        'state': 'PENDING', 'changed': True}
    assert [(c.retry, c.final, c.kind, c.reason) for c in env.charged] == [
        ('checks_failed_retry', 'checks_failed_final', 'verification', 'verification v1 failed')]


@pytest.mark.parametrize('rows_, acceptance', [
    ([('PASSED', ()), ('ERROR', ())], ()),
    ([('RUNNING', ())], ()),
    ([], ()),
    ([('PASSED', ({'index': 0, 'result': 'satisfied'},))], ('a', 'b')),
])
def test_settle_task_waits_on_any_non_passed(env, rows_, acceptance):
    # verification.py:309-310
    env.rows[(entities.Task, 'task1')].acceptance = acceptance
    for i, (state, criteria) in enumerate(rows_):
        env.add(entities.Verification, _verif('v%d' % i, ('task', 'task1'), 'ex1', state,
                                              criteria=criteria))
    assert verification.settle_task(env, actor='a', task_id='task1') == {
        'state': 'VERIFYING', 'changed': False}
    assert env.fire == []


@pytest.mark.parametrize('branch, fields', [
    ('mb1.k1', {'integration_state': 'PENDING'}),
    ('other', None),
])
def test_settle_task_passed_sets_integration_pending_on_own_branch(env, branch, fields):
    # verification.py:311-316
    env.rows[(entities.Execution, 'ex1')].branch = branch
    env.add(entities.Verification, _verif('v1', ('task', 'task1'), 'ex1', 'PASSED'))
    assert verification.settle_task(env, actor='a', task_id='task1') == {
        'state': 'SUCCEEDED', 'changed': True}
    assert env.fire[0].trigger == 'checks_passed'
    assert env.fire[0].reason == 'verification v1 passed'
    assert env.fire[0].fields == fields


def test_uncovered_and_task_branch(env):
    # verification.py:319-324 and 327-334
    t = NS(acceptance=('a', 'b', 'c'))
    vs = [NS(state='PASSED', criteria=[{'index': 0, 'result': 'satisfied'},
                                       {'index': 1, 'result': 'failed'}]),
          NS(state='FAILED', criteria=[{'index': 2, 'result': 'satisfied'}]),
          NS(state='PASSED', criteria=[{'index': 1, 'result': 'satisfied'}])]
    assert verification.uncovered(t, vs) == [2]
    assert verification.task_branch(NS(mission_id='m1', key='k1')) == 'mb1.k1'
