"""P22 (inventory row 2, Q469): deleting a session removes the harness's one
conversation file and hides Archeus's record. It cannot be undone, so every
refusal below is asserted with the files still there."""

import json
import os
import subprocess
import sys

import pytest

from archeus.core.application import sessions as S
from archeus.core.application.world import Conflict
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.core.sessions.service import SessionService
from archeus.harnesses.sessions import ClaudeCodeSessions, FakeSessions, PiSessions
from archeus.infra.db import Database
from claude_sessions import harnesses, paths

from v1.integration.test_execution_http import _observe_token, _post
from v1.integration.test_sessions_http import _register, core  # noqa: F401

SAID = 'the words that were said'


def _file(s):
    return FakeSessions(s['harness_id']).path(s['provider_session_ref'])


def _get(tc, sid):
    return tc.http('GET', '/v1/sessions/%s' % sid).json()


def _closed(tc, tmp_path, **kw):
    s = _register(tc, tmp_path, **kw)
    assert _post(tc, '/v1/sessions/%s/close' % s['id']).status == 200
    return _get(tc, s['id'])


def _delete(tc, s, token=None, **body):
    body.setdefault('expected_version', s['version'])
    return _post(tc, '/v1/sessions/%s/delete' % s['id'], body, token=token)


def _listed(tc):
    return [x['id'] for x in tc.http('GET', '/v1/sessions').json()['sessions']]


def _token(tc, scopes):
    code = tc.http('POST', '/v1/devices/launch/code', body={'scopes': scopes}).json()['code']
    return tc.http('POST', '/v1/devices/launch/redeem',
                   body={'code': code, 'platform': 'web'}).json()['token']


def test_delete_removes_that_file_only_and_the_event_holds_no_text_or_path(core, tmp_path):
    s = _closed(core, tmp_path, turns=(('user', SAID),))
    other = _register(core, tmp_path)
    got = _delete(core, s)
    assert got.status == 200 and got.json()['deleted_at'], got.body
    assert not os.path.exists(_file(s)) and os.path.isfile(_file(other))
    assert _listed(core) == [other['id']]
    assert _get(core, s['id'])['deleted_at']
    events = [e for e in core.client().events(0) if e['type'].startswith('session.delete')]
    assert [(e['type'], e['subject']['id']) for e in events] == [
        ('session.delete_requested', s['id']), ('session.deleted', s['id'])]
    said = json.dumps([e['payload'] for e in events])
    assert SAID not in said and s['provider_session_ref'] not in said
    assert str(tmp_path.name) not in said
    assert _delete(core, s).status == 200                       # asked twice: still deleted
    for path, body in (('resume', {'request_id': 'r'}), ('rename', {'title': 't'}),
                       ('handoff', {'request_id': 'h', 'harness_id': 'fake_b'})):
        assert _post(core, '/v1/sessions/%s/%s' % (s['id'], path), body).status == 409, path


def test_delete_is_refused_without_the_version_seen_and_while_open(core, tmp_path):
    s = _closed(core, tmp_path)
    path = '/v1/sessions/%s/delete' % s['id']
    assert _post(core, path, {}).status == 400
    assert _post(core, path, {'expected_version': None}).status == 400
    assert _delete(core, s, path=_file(s)).status == 400        # never a path from the request
    got = _delete(core, s, expected_version=s['version'] - 1)
    assert got.status == 409 and got.json()['error'] == 'version_conflict', got.body
    open_ = _get(core, _register(core, tmp_path)['id'])
    got = _delete(core, open_)
    assert got.status == 409 and 'open' in got.json()['detail']['why'], got.body
    assert os.path.isfile(_file(s)) and os.path.isfile(_file(open_))
    assert len(_listed(core)) == 2


def test_delete_needs_admin(core, tmp_path):
    s = _closed(core, tmp_path)
    for token in (_observe_token(core), _token(core, ['observe', 'control', 'approve'])):
        got = _delete(core, s, token=token)
        assert got.status == 403 and got.json()['detail']['scope'] == 'admin', got.body
    assert os.path.isfile(_file(s))


def test_another_open_session_on_the_same_conversation_keeps_the_file(core, tmp_path):
    s = _closed(core, tmp_path)
    again = _post(core, '/v1/sessions', {'harness_id': 'fake_a', 'cwd': str(tmp_path),
                                         'provider_session_ref': s['provider_session_ref']})
    assert again.status == 200, again.body
    assert _delete(core, s).status == 409 and os.path.isfile(_file(s))


def test_a_file_already_gone_is_not_an_error_and_a_mission_still_opens(core, tmp_path):
    mid = _post(core, '/v1/missions', {'title': 'Uses it', 'objective': 'o'}).json()['id']
    s = _register(core, tmp_path)
    assert _post(core, '/v1/sessions/%s/link' % s['id'], {'mission_id': mid}).status == 200
    assert _post(core, '/v1/sessions/%s/close' % s['id']).status == 200
    s = _get(core, s['id'])
    os.remove(_file(s))
    assert _delete(core, s).status == 200
    assert core.http('GET', '/v1/missions/%s' % mid).status == 200
    assert _get(core, s['id'])['mission_id'] == mid
    (done,) = [e for e in core.client().events(0) if e['type'] == 'session.deleted']
    assert done['payload'] == {'file': 'already_gone'}


@pytest.mark.parametrize('removed', [True, False])
def test_a_crash_between_intent_and_result_is_recorded_at_the_next_start(core, tmp_path, removed):
    s = _closed(core, tmp_path)
    user = Ref('user_device', ids.new_id('principal'))
    core.core.db.writer.execute(S.request_delete, {
        'actor': user, 'session_id': s['id'], 'expected_version': s['version']})
    if removed:
        os.remove(_file(s))
    core.restart()
    got = _get(core, s['id'])
    assert got['deleting_at'] is None
    if removed:
        assert got['deleted_at'] and _listed(core) == []
    else:                                           # the start removes nothing by itself
        assert got['deleted_at'] is None and got['delete_error'] and os.path.isfile(_file(s))
        assert _delete(core, got).status == 200 and not os.path.exists(_file(s))


# ── the command and the real adapters, without a running Core ───────────────

@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude-config'))
    # the default home is read at import: without this a session with no account would
    # resolve into the real one
    monkeypatch.setattr(harnesses, 'home_dir', lambda hid=None: str(tmp_path / 'claude-config'))
    d = Database.open()
    try:
        yield d
    finally:
        d.close()


USER = Ref('user_device', ids.new_id('principal'))


def _seed(db, *rows):
    def seed(tx, **_):                          # a write names an event, any one here
        for r in rows:
            tx.insert(r, actor=USER)
        tx.append(new_event('session.observed', Ref('session', rows[0].id), USER, payload={},
                            workspace=ids.GLOBAL_WORKSPACE))
    db.writer.execute(seed, {})


def _row(cwd, ref, harness='claude_code', **kw):
    return entities.Session(id=ids.new_id('session'), harness_id=harness,
                            workspace_id=ids.GLOBAL_WORKSPACE, cwd=str(cwd), mode='manual',
                            provider_session_ref=ref, state='CLOSED', **kw)


def _ask(db, row):
    service = SessionService(db, system=Ref('system', ids.new_id('principal')), node=None,
                             adapters=[ClaudeCodeSessions(), PiSessions(),
                                       FakeSessions('fake_a')])
    return service.delete(USER, session_id=row.id, expected_version=1)


def _transcript(tmp_path, cwd, name):
    folder = tmp_path / 'claude-config' / 'projects' / paths.encode_component(str(cwd))
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text('{}', encoding='utf-8')
    return folder / name


def test_the_claude_adapter_removes_the_one_transcript(db, tmp_path):
    cwd = tmp_path / 'work'
    mine, other = (_transcript(tmp_path, cwd, n) for n in ('abc-1.jsonl', 'abc-2.jsonl'))
    side = mine.parent / 'abc-1'
    side.mkdir()
    row = _row(cwd, 'abc-1')
    _seed(db, row)
    assert _ask(db, row)['deleted_at']
    assert not mine.exists() and other.is_file() and side.is_dir()


@pytest.mark.parametrize('ref', ['../secret', '..\\secret', 'a/../../secret', 'C:secret',
                                 'abc:stream', '..'])
def test_a_reference_that_is_not_one_plain_name_deletes_nothing(db, tmp_path, ref):
    cwd = tmp_path / 'work'
    kept = _transcript(tmp_path, cwd, 'abc.jsonl')
    secret = kept.parent.parent / 'secret.jsonl'
    secret.write_text('{}', encoding='utf-8')
    row = _row(cwd, ref)
    _seed(db, row)
    with pytest.raises(Conflict):
        _ask(db, row)
    assert secret.is_file() and kept.is_file()


def _link_folder(at, target):
    if sys.platform == 'win32':                 # a junction needs no privilege
        subprocess.run(['cmd', '/c', 'mklink', '/J', str(at), str(target)], check=True,
                       capture_output=True)
    else:
        os.symlink(target, at, target_is_directory=True)


def test_a_project_folder_that_is_a_link_deletes_nothing(db, tmp_path):
    cwd = tmp_path / 'work'
    elsewhere = tmp_path / 'elsewhere'
    elsewhere.mkdir()
    (elsewhere / 'abc.jsonl').write_text('{}', encoding='utf-8')
    projects = tmp_path / 'claude-config' / 'projects'
    projects.mkdir(parents=True)
    _link_folder(projects / paths.encode_component(str(cwd)), elsewhere)
    row = _row(cwd, 'abc')
    _seed(db, row)
    with pytest.raises(Conflict, match='link'):
        _ask(db, row)
    assert (elsewhere / 'abc.jsonl').is_file()


def test_a_transcript_that_is_a_link_deletes_neither(db, tmp_path):
    cwd = tmp_path / 'work'
    target = _transcript(tmp_path, cwd, 'target.jsonl')
    try:
        os.symlink(target, target.parent / 'abc.jsonl')
    except OSError:
        pytest.skip('this account may not make a file link')
    row = _row(cwd, 'abc')
    _seed(db, row)
    with pytest.raises(Conflict, match='link'):
        _ask(db, row)
    assert target.is_file() and os.path.islink(target.parent / 'abc.jsonl')


def test_an_account_folder_that_is_not_there_is_not_taken_for_a_deleted_file(db, tmp_path):
    row = _row(tmp_path / 'work', 'abc')
    _seed(db, row)
    with pytest.raises(Conflict, match='account folder'):
        _ask(db, row)


@pytest.mark.parametrize('harness, ref, words', [('pi', 'abc', 'archive'),
                                                 ('claude_code', None, 'archive')])
def test_what_cannot_be_deleted_says_so_and_offers_archive(db, tmp_path, harness, ref, words):
    row = _row(tmp_path, ref, harness=harness)
    _seed(db, row)
    with pytest.raises(Conflict, match=words):
        _ask(db, row)


def test_a_live_execution_on_the_conversation_refuses(db, tmp_path):
    fake = FakeSessions('fake_a')
    fake.write('abc', [('user', 'x')])
    row = _row(tmp_path, 'abc', harness='fake_a')
    mid, pid, tid = (ids.new_id(k) for k in ('mission', 'plan', 'task'))
    _seed(db, row,
          entities.Mission(id=mid, workspace_id=ids.GLOBAL_WORKSPACE, title='M', objective='o',
                           state='EXECUTING'),
          entities.Plan(id=pid, mission_id=mid, state='APPROVED'),
          entities.Task(id=tid, plan_id=pid, mission_id=mid, key='t', title='T',
                        kind='code_change', state='RUNNING', max_attempts=2),
          entities.Execution(id=ids.new_id('execution'), task_id=tid, mission_id=mid, plan_id=pid,
                             attempt=1, state='PAUSED', harness_id='fake_a',
                             adapter_state={'session': 'abc'}))
    with pytest.raises(Conflict, match='execution'):
        _ask(db, row)
    assert os.path.isfile(fake.path('abc'))
