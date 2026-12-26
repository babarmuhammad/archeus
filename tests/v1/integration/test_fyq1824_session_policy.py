"""ADR-0055 on real processes (the fake harness): a failed check, then the correction in
the kept session or a fresh one, the recorded reason, and the fallback of clause 6."""

import time

import pytest

from archeus.core.application import commands, executions as X, resources, sessions, trace, world
from archeus.core.domain import entities
from archeus.harnesses import base
from archeus.infra.db import rows

from v1.integration.test_context_capacity import USAGE, _git_project, _ready_in
from v1.integration.test_execution import DONE, Rig
from v1.integration.test_policy import task

SESSION = lambda **kw: dict({'emit': {'type': 'session', 'session_id': 's1'}}, **kw)  # noqa: E731


@pytest.fixture
def x(db):
    rig = Rig(db)
    rig.started = []
    fake = rig.registry.get('fake')
    real = fake.start

    def start(spec, **kw):
        rig.started.append(spec)
        return real(spec, **kw)
    fake.start = start
    yield rig
    rig.cleanup()


def _execs(x, mid):
    return sorted(x.all(entities.Execution, mission_id=mid), key=lambda e: e.attempt)


def _mission(x, tmp_path, prefs=None, *steps, attempts=2):
    _root, pid = _git_project(x, tmp_path)
    x.scenarios['t1'] = list(steps) or [SESSION(), USAGE(20000), DONE]
    mid = _ready_in(x, pid, task('t1', 'write_repo', max_attempts=attempts))
    if prefs is not None:
        x.do(resources.set_mission_resources, who=x.user, mission_id=mid, preferences=prefs)
    return mid


def _fail_check(x, mid, times=1):
    """Run until *times* attempts have failed their check, then let checks pass."""
    tid = x.task_of(mid).id
    x.engine.verifier.failing = {tid}
    x.drive(mid, lambda: len([v for v in x.all(entities.Verification)
                              if v.state == 'FAILED']) >= times)
    x.engine.verifier.failing = set()


def _attempt(x, mid, n, *states):
    return x.drive(mid, lambda: next((e for e in _execs(x, mid) if e.attempt == n
                                      and e.state in (states or ('ENDED_OK',))), None))


def test_check_failed_to_the_kept_session_and_the_reason_a_person_reads(x, tmp_path):
    mid = _mission(x, tmp_path)
    _fail_check(x, mid)
    second = _attempt(x, mid, 2)
    first = _execs(x, mid)[0]
    assert first.session_choice == {'kept': False, 'condition': 'first_attempt', 'from': None}
    assert second.session_choice == {'kept': True, 'condition': 'first_correction',
                                     'from': first.id}
    spec = x.started[1]
    assert spec.resume_ref == 's1'
    assert 'What failed in attempt 1' in spec.prompt
    with x.db.read() as r:
        t = trace.trace(r, mid, x.registry)
    said = {e['attempt']: e['session'] for e in t['executions']}
    assert said[2]['text'].startswith('Kept the session of the attempt before')
    assert said[1]['text'].startswith('Fresh session: this is the first attempt')


def test_a_mission_set_to_new_never_keeps(x, tmp_path):
    mid = _mission(x, tmp_path, {'session_policy': 'new'})
    _fail_check(x, mid)
    assert _attempt(x, mid, 2).session_choice['condition'] == 'policy_new'
    assert x.started[1].resume_ref is None


def test_a_second_correction_starts_fresh(x, tmp_path):
    mid = _mission(x, tmp_path, attempts=3)
    _fail_check(x, mid, times=2)
    third = _attempt(x, mid, 3)
    assert third.session_choice['condition'] == 'second_correction'
    assert x.started[2].resume_ref is None


def test_a_session_a_person_holds_too_is_not_kept(x, tmp_path):
    mid = _mission(x, tmp_path)
    x.do(sessions.open_session, who=x.user, harness_id='fake', cwd=str(tmp_path),
         mode='manual', provider_session_ref='s1')
    _fail_check(x, mid)
    assert _attempt(x, mid, 2).session_choice['condition'] == 'session_in_use'


def test_a_resume_that_fails_is_uncharged_and_the_next_one_is_fresh_with_the_checkpoint(
        x, tmp_path):
    mid = _mission(x, tmp_path, None, SESSION(), USAGE(20000, attempt=1),
                   {'exit': 1, 'resumed': True}, DONE)
    _fail_check(x, mid)
    third = _attempt(x, mid, 3)
    second = _execs(x, mid)[1]
    assert (second.state, second.stop_reason, second.charged) == (
        'ENDED_ERROR', 'resume_failed', False)
    assert third.session_choice['condition'] == 'resume_failed'
    assert x.started[2].resume_ref is None
    assert 'Derived by Archeus at event' in x.started[2].prompt
    with x.db.read() as r:
        assert X.charged_attempts(_Tx(r), third.task_id) == 2


def test_a_harness_that_refuses_the_resume_is_the_same_fallback_not_a_spawn_failure(
        x, tmp_path):
    fake = x.registry.get('fake')
    real = fake.start

    def start(spec, **kw):
        if spec.resume_ref:
            raise base.SpawnFailed('no such session')
        return real(spec, **kw)
    fake.start = start
    mid = _mission(x, tmp_path)
    _fail_check(x, mid)
    third = _attempt(x, mid, 3)
    second = _execs(x, mid)[1]
    assert (second.stop_reason, second.charged) == ('resume_failed', False)
    assert third.session_choice['condition'] == 'resume_failed'


def test_a_kept_process_that_dies_without_a_word_is_uncharged_too(x, tmp_path):
    mid = _mission(x, tmp_path)
    _fail_check(x, mid)
    while len(_execs(x, mid)) < 2:          # dispatched, and the manager not passed
        assert x.engine.step(mid)['changed']
    second = _execs(x, mid)[1]
    kw = dict(who=x.system, execution_id=second.id)
    x.do(X.prepare_process, token_digest='0' * 64, workdir=_execs(x, mid)[0].workdir,
         branch=_execs(x, mid)[0].branch, process_seq=1, isolated=False, can_resume=True, **kw)
    x.do(X.record_process, pid=1, create_time=1.0, process_seq=1, **kw)
    x.do(X.record_end, exit_code=1, output=False, **kw)
    got = x.state(second.id)
    assert (got.stop_reason, got.charged) == ('resume_failed', False)


def test_a_project_default_reaches_its_new_missions(x, tmp_path):
    _root, pid = _git_project(x, tmp_path)
    with x.db.read() as r:
        v = rows.get(r, entities.Project, pid).version
    x.do(world.set_project_defaults, who=x.user, project_id=pid, expected_version=v,
         resource_preferences={'session_policy': 'new'}, harnesses=('fake',))
    mid = x.do(commands.create_mission, who=x.user, title='M', objective='o', project_id=pid)['id']
    assert x.m(mid).resource_preferences['session_policy'] == 'new'


def test_only_auto_and_new_are_policies(x):
    mid = x.mission('M')
    with pytest.raises(ValueError):
        x.do(resources.set_mission_resources, who=x.user, mission_id=mid,
             preferences={'session_policy': 'from_session'})


class _Tx:
    def __init__(self, conn):
        self.conn = conn

    def where(self, cls, **eq):
        return rows.where(self.conn, cls, **eq)


def test_the_command_line_shows_and_sets_it_and_keeps_the_other_preferences(tc, capsys):
    from archeus.cli import main as cli
    mid = tc.http('POST', '/v1/missions', body={
        'title': 'M', 'objective': 'o', 'idempotency_key': 'k1'}).json()['id']
    assert tc.http('POST', '/v1/missions/%s/resources' % mid, body={
        'forbidden_harnesses': ['fake'], 'idempotency_key': 'k2'}).status == 200
    # the engine moves a new mission for a moment, and a save names the version it read
    seen, deadline = None, time.monotonic() + 30
    while time.monotonic() < deadline:
        now = tc.http('GET', '/v1/missions/%s' % mid).json()['version']
        if now == seen:
            break
        seen = now
        time.sleep(1)
    assert cli.main(['session-policy', mid]) == 0
    assert 'auto' in capsys.readouterr().out
    assert cli.main(['session-policy', mid, 'new']) == 0
    assert 'always a new session' in capsys.readouterr().out
    got = tc.http('GET', '/v1/missions/%s' % mid).json()['resource_preferences']
    assert (got['session_policy'], got['forbidden_harnesses']) == ('new', ['fake'])


def test_another_task_never_takes_the_session_of_the_one_before_it(x, tmp_path):
    _root, pid = _git_project(x, tmp_path)
    x.scenarios['t1'] = x.scenarios['t2'] = [SESSION(), USAGE(20000), DONE]
    mid = _ready_in(x, pid, task('t1', 'write_repo'),
                    task('t2', 'write_repo', depends_on=['t1']))
    second = x.drive(mid, lambda: next((e for e in _execs(x, mid)
                                        if e.task_id == x.task_of(mid, 't2').id
                                        and e.state == 'ENDED_OK'), None))
    assert second.session_choice == {'kept': False, 'condition': 'first_attempt', 'from': None}
    assert all(s.resume_ref is None for s in x.started)
