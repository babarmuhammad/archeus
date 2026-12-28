"""ADR-0055 on real processes (the fake harness): a failed check, then the correction in
the kept session or a fresh one, the recorded reason, and the fallback of clause 6."""

import time
from dataclasses import replace

import pytest

from archeus.core.application import (cleanup, commands, executions as X, resources,
                                      sessions, trace, world)
from archeus.core.application.errors import Conflict
from archeus.core.domain import entities
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.harnesses import base
from archeus.harnesses.claude_code import adapter as claude
from archeus.infra.db import rows

from v1.integration.test_context_capacity import USAGE, _git_project, _ready_in
from v1.integration.test_execution import DONE, Rig
from v1.integration.test_policy import task

SESSION = lambda **kw: dict({'emit': {'type': 'session', 'session_id': 's1'}}, **kw)  # noqa: E731
#: which model answered, as a real harness reports it: without it nothing is kept
SERVED = {'emit': {'type': 'model', 'model': 'fake-small fake-large'}}


@pytest.fixture
def x(db, tmp_path):
    rig = Rig(db)
    rig.started = []
    fake = rig.registry.get('fake')
    # a real harness names its account's home and inventories its settings; without
    # either, what would be kept is unknown
    fake.default_account = lambda: base.default_ref('fake', str(tmp_path / 'home'))
    fake.inventory = lambda spec, isolated=False: {'sources': []}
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
    x.scenarios['t1'] = list(steps) or [SESSION(), SERVED, USAGE(20000), DONE]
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
    mid = _mission(x, tmp_path, None, SESSION(), SERVED, USAGE(20000, attempt=1),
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
            raise base.ResumeRefused('no such session')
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
         branch=_execs(x, mid)[0].branch, process_seq=1, isolated=False, can_resume=True,
         inventory_sha256=_execs(x, mid)[0].inventory_sha256, inventory_size=1, **kw)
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


def test_from_session_without_a_session_is_no_policy(x):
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
    assert cli.main(['sessionpolicy', mid]) == 0
    assert 'auto' in capsys.readouterr().out
    assert cli.main(['sessionpolicy', mid, 'new']) == 0
    assert 'always a new session' in capsys.readouterr().out
    got = tc.http('GET', '/v1/missions/%s' % mid).json()['resource_preferences']
    assert (got['session_policy'], got['forbidden_harnesses']) == ('new', ['fake'])


def test_another_task_never_takes_the_session_of_the_one_before_it(x, tmp_path):
    _root, pid = _git_project(x, tmp_path)
    x.scenarios['t1'] = x.scenarios['t2'] = [SESSION(), SERVED, USAGE(20000), DONE]
    mid = _ready_in(x, pid, task('t1', 'write_repo'),
                    task('t2', 'write_repo', depends_on=['t1']))
    second = x.drive(mid, lambda: next((e for e in _execs(x, mid)
                                        if e.task_id == x.task_of(mid, 't2').id
                                        and e.state == 'ENDED_OK'), None))
    assert second.session_choice == {'kept': False, 'condition': 'first_attempt', 'from': None}
    assert all(s.resume_ref is None for s in x.started)


# ── after the review ────────────────────────────────────────────────────────

#: what the Claude adapter makes of a resume it refuses
REFUSED = claude._ERR['error_during_execution']


def test_the_error_claude_gives_a_refused_resume_is_a_failed_resume(x, tmp_path, monkeypatch):
    mid = _mission(x, tmp_path, None, SESSION(), SERVED, USAGE(20000, attempt=1),
                   {'emit': {'type': 'error', 'kind': REFUSED}, 'resumed': True},
                   {'exit': 1, 'resumed': True}, DONE)
    _fail_check(x, mid)
    third = _attempt(x, mid, 3)
    second = _execs(x, mid)[1]
    assert (second.failure, second.stop_reason, second.charged) == (
        None, 'resume_failed', False)
    assert third.session_choice['condition'] == 'resume_failed'
    assert 'Derived by Archeus at event' in x.started[2].prompt
    # and it says nothing about the account that ran it
    aid = x.do(resources.register_account, who=x.user, harness_id='fake', label='a',
               auth_kind='api_key', home_ref=str(tmp_path / 'acc'),
               auth={'ok': True, 'detail': ''})['id']
    _set(x, entities.Execution, second.id, account_id=aid)
    monkeypatch.setattr(X, 'STORM', 1)
    assert x.do(X.accounts_tick, who=x.system)['moved'] == []


def _set(x, cls, entity_id, **fields):
    def change(tx, actor):
        tx.update(cls, entity_id, fields, actor=actor)
        kind, payload = (
            ('session.delete_requested', {}) if cls is entities.Session else
            ('execution.progress', {'offset': 0, 'events': 0, 'last': [], 'usage': None}))
        tx.append(new_event(kind, Ref(cls.__name__.lower(), entity_id), actor, payload=payload))
    x.do(change, who=x.system)


def _dispatched(x, tmp_path):
    """(mid, first, second): attempt 2 dispatched and the manager not passed."""
    mid = _mission(x, tmp_path)
    _fail_check(x, mid)
    while len(_execs(x, mid)) < 2:
        assert x.engine.step(mid)['changed']
    return (mid, *_execs(x, mid))


def _prepare(x, first, second, **over):
    kw = dict(token_digest='0' * 64, workdir=first.workdir, branch=first.branch, process_seq=1,
              isolated=False, can_resume=True, inventory_sha256=first.inventory_sha256,
              inventory_size=1)
    out = x.do(X.prepare_process, who=x.system, execution_id=second.id, **dict(kw, **over))
    return out, x.state(second.id).session_choice['condition']


def _run(x, second):
    x.do(X.record_process, who=x.system, execution_id=second.id, pid=1, create_time=1.0,
         process_seq=1)


def _other_previous(x, first, monkeypatch):
    """The attempt before is not the one a check failed."""
    other = replace(first, id='exe_00000000000000000000000000')
    monkeypatch.setattr(X, 'previous_attempt', lambda tx, e: other)


#: (stored fact changed, what prepare_process is given, the condition it must name)
FACTS = {
    'as_it_is': (None, {}, 'first_correction'),
    'failed_check_of_another': (_other_previous, {}, 'no_failed_check'),
    'isolated_now': (None, {'isolated': True}, 'isolated'),
    'isolated_before': (lambda x, f: _set(x, entities.Execution, f.id, isolated=True), {},
                        'isolated'),
    'other_settings': (None, {'inventory_sha256': 'a' * 64}, 'permission_changed'),
    'settings_unknown': (None, {'inventory_sha256': None}, 'permission_changed'),
    'home_unknown': (lambda x, f: _set(x, entities.Execution, f.id, route_decision_id=None), {},
                     'account_changed'),
    'model_never_observed': (lambda x, f: _set(x, entities.Execution, f.id,
                                               served_level='REQUESTED'), {}, 'model_unknown'),
    'another_model_served': (lambda x, f: _set(x, entities.Execution, f.id, model='opus',
                                               served_model='claude-sonnet-x'), {},
                             'model_changed'),
    'harness_cannot_resume': (None, {'can_resume': False}, 'cannot_resume'),
}


@pytest.mark.parametrize('name', list(FACTS))
def test_the_facts_core_gathers_reach_the_decision(x, tmp_path, name, monkeypatch):
    change, over, condition = FACTS[name]
    _mid, first, second = _dispatched(x, tmp_path)
    if change is _other_previous:
        change(x, first, monkeypatch)
    elif change:
        change(x, first)
    if name == 'another_model_served':
        _set(x, entities.Execution, second.id, model='opus')
    assert _prepare(x, first, second, **over)[1] == condition


@pytest.mark.parametrize('work', ['hook', 'pressure', 'usage'])
def test_a_kept_process_that_did_work_and_failed_is_charged(x, tmp_path, work):
    _mid, first, second = _dispatched(x, tmp_path)
    assert _prepare(x, first, second)[1] == 'first_correction'
    _run(x, second)
    if work == 'hook':
        _set(x, entities.Execution, second.id, hook_seq=1)
    x.do(X.record_end, who=x.system, execution_id=second.id, exit_code=1,
         usage={'output_tokens': 5} if work == 'usage' else None) if work != 'pressure' else (
        x.do(X.record_progress, who=x.system, execution_id=second.id, offset=1, events=1,
             pressure=0.2),
        x.do(X.record_end, who=x.system, execution_id=second.id, exit_code=1))
    got = x.state(second.id)
    assert (got.stop_reason, got.charged) == (None, True)


def test_work_seen_while_it_ran_is_not_hidden_by_an_end_report_of_zeros(x, tmp_path):
    _mid, first, second = _dispatched(x, tmp_path)
    _prepare(x, first, second)
    _run(x, second)
    _set(x, entities.Execution, second.id, usage={'tokens_out': 5})
    x.do(X.record_end, who=x.system, execution_id=second.id, exit_code=1,
         usage={'input_tokens': 0, 'output_tokens': 0})
    assert (x.state(second.id).stop_reason, x.state(second.id).charged) == (None, True)


@pytest.mark.parametrize('failure', ['limit', 'auth'])
def test_a_limit_or_a_sign_in_failure_is_not_a_failed_resume(x, tmp_path, failure):
    _mid, first, second = _dispatched(x, tmp_path)
    _prepare(x, first, second)
    _run(x, second)
    x.do(X.record_end, who=x.system, execution_id=second.id, exit_code=1, failure=failure)
    got = x.state(second.id)
    assert got.failure == failure and got.stop_reason != 'resume_failed'


def test_a_tool_that_cannot_resume_gets_a_fresh_session(x, tmp_path):
    fake = x.registry.get('fake')
    fake._caps = frozenset(fake._caps) - {'resume'}
    mid = _mission(x, tmp_path)
    _fail_check(x, mid)
    second = _attempt(x, mid, 2)
    assert second.session_choice['condition'] == 'cannot_resume'
    assert x.started[1].resume_ref is None


def test_a_settings_list_that_was_cut_short_is_not_taken_for_unchanged(x, tmp_path):
    """Two lists cut at the same length read the same, whatever was left out."""
    x.registry.get('fake').inventory = lambda spec, isolated=False: {'sources': [],
                                                                     'truncated': True}
    mid = _mission(x, tmp_path)
    _fail_check(x, mid)
    second = _attempt(x, mid, 2)
    assert second.session_choice['condition'] == 'permission_changed'
    assert x.started[1].resume_ref is None


def test_an_exit_0_that_reports_a_task_failure_is_not_a_failed_resume(x, tmp_path):
    _mid, first, second = _dispatched(x, tmp_path)
    _prepare(x, first, second)
    _run(x, second)
    x.do(X.record_end, who=x.system, execution_id=second.id, exit_code=0, failure='task')
    assert x.state(second.id).stop_reason is None


def test_a_spawn_failure_that_is_not_the_resume_stays_a_spawn_failure(x, tmp_path):
    fake = x.registry.get('fake')
    real = fake.start

    def start(spec, **kw):
        if spec.resume_ref:
            raise base.SpawnFailed('no program')
        return real(spec, **kw)
    fake.start = start
    mid = _mission(x, tmp_path)
    _fail_check(x, mid)
    third = _attempt(x, mid, 3)
    second = _execs(x, mid)[1]
    assert (second.stop_reason, second.charged) == ('spawn', False)
    assert third.session_choice['condition'] == 'not_ended_normally'


def _session_of(x, first):
    return next(s for s in x.all(entities.Session) if s.execution_id == first.id)


def _version(x, sid):
    with x.db.read() as r:
        return rows.get(r, entities.Session, sid).version


def _delete(x, sid):
    return x.do(sessions.request_delete, who=x.user, session_id=sid,
                expected_version=_version(x, sid))


def test_the_conversation_a_kept_attempt_holds_cannot_be_deleted_or_cleaned(x, tmp_path):
    _mid, first, second = _dispatched(x, tmp_path)
    _prepare(x, first, second)
    assert x.state(second.id).adapter_state['session'] == 's1'
    with pytest.raises(Conflict):
        _delete(x, _session_of(x, first).id)
    _set(x, entities.Execution, first.id, adapter_state=None)
    _set(x, entities.Session, _session_of(x, first).id, provider_session_ref=None)
    assert 's1' in cleanup._recorded(x.db)          # named by the kept attempt alone


@pytest.mark.parametrize('field', ['deleted_at', 'deleting_at'])
def test_a_conversation_deleted_or_being_deleted_is_not_kept(x, tmp_path, field):
    _mid, first, second = _dispatched(x, tmp_path)
    _set(x, entities.Session, _session_of(x, first).id, **{field: '2026-01-01T00:00:00Z'})
    out, condition = _prepare(x, first, second)
    assert (condition, out['resume_ref']) == ('session_deleted', None)


def test_the_session_recorded_early_is_not_taken_for_a_reported_one(x, tmp_path):
    _mid, first, second = _dispatched(x, tmp_path)
    _prepare(x, first, second)
    _run(x, second)
    x.do(X.record_end, who=x.system, execution_id=second.id, exit_code=1)
    assert x.state(second.id).stop_reason == 'resume_failed'
    assert _session_of(x, second).provider_session_ref is None


def test_a_replanned_task_starts_fresh(x, tmp_path):
    mid = _mission(x, tmp_path, attempts=1)
    old = x.task_of(mid).id
    _fail_check(x, mid)
    x.drive(mid, lambda: x.m(mid).state == 'REPLANNING')
    x.propose(mid, task('t1', 'write_repo'))
    new = x.drive(mid, lambda: next((e for e in _execs(x, mid)
                                     if e.task_id != old and e.state == 'ENDED_OK'), None))
    assert new.session_choice == {'kept': False, 'condition': 'first_attempt', 'from': None}
    assert all(s.resume_ref is None for s in x.started)
