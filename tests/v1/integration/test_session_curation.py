"""P22 (inventory rows 2, 3, 5): rename, archive and restore a session, and read
its stored transcript. Archive and rename are Archeus's own records; the
harness's files are only ever read."""

import json
import os

from archeus.core.sessions import service
from archeus.harnesses.sessions import ClaudeCodeSessions, FakeSessions

from v1.integration.test_execution_http import _observe_token, _post
from v1.integration.test_sessions_http import _register, core  # noqa: F401


def _get(tc, sid, offset=None, token=None):
    path = '/v1/sessions/%s/transcript' % sid
    if offset is not None:
        path += '?offset=%d' % offset
    return tc.http('GET', path, **({'token': token} if token else {}))


def test_rename_sets_clears_and_bounds_the_title(core, tmp_path):
    s = _register(core, tmp_path)
    path = '/v1/sessions/%s/rename' % s['id']
    assert _post(core, path, {'title': '  Fix the login  '}).json()['title'] == 'Fix the login'
    assert core.http('GET', '/v1/sessions').json()['sessions'][0]['title'] == 'Fix the login'
    assert _post(core, path, {'title': ''}).json()['title'] is None
    assert _post(core, path, {'title': 'x' * 201}).status == 400
    assert _post(core, path, {'title': 'a\nb'}).status in (400, 409)
    home = '/home/someone'
    got = _post(core, path, {'title': 'in %s sk-ant-api03-%s' % (home, 'A' * 40)}).json()['title']
    assert home not in got and 'A' * 40 not in got


def test_archive_and_restore_touch_only_archeus_records(core, tmp_path):
    s = _register(core, tmp_path)
    provider = FakeSessions('fake_a').path(s['provider_session_ref'])
    with open(provider, 'rb') as f:
        before = f.read()
    path = '/v1/sessions/%s/archive' % s['id']
    got = _post(core, path, {'archived': True}).json()
    assert got['archived_at'] and got['state'] == 'OPEN'
    assert _post(core, path, {'archived': True}).json()['archived_at'] == got['archived_at']
    assert _post(core, path, {'archived': False}).json()['archived_at'] is None
    assert _post(core, path, {}).status == 400
    with open(provider, 'rb') as f:
        assert f.read() == before
    types = [e['type'] for e in core.client().events(0)]
    assert types.count('session.archived') == 2


def test_a_conversation_is_not_read_without_control(core, tmp_path):     # Q479
    s = _register(core, tmp_path)
    assert _get(core, s['id']).status == 200
    got = _get(core, s['id'], token=_observe_token(core))
    assert got.status == 403 and got.json()['detail']['scope'] == 'control'


def test_rename_and_archive_need_control(core, tmp_path):
    s = _register(core, tmp_path)
    obs = _observe_token(core)
    for path, body in (('rename', {'title': 't'}), ('archive', {'archived': True})):
        assert _post(core, '/v1/sessions/%s/%s' % (s['id'], path), body, token=obs).status == 403


def test_the_transcript_is_paged_redacted_and_cut(core, tmp_path):
    home = '/home/someone'
    turns = [('user', 'see %s/x.txt and sk-ant-api03-%s' % (home, 'B' * 40)),
             ('assistant', 'y' * 30000)]
    turns += [('user', 'turn %d' % i) for i in range(2, 130)]
    s = _register(core, tmp_path, turns=turns)
    first = _get(core, s['id']).json()
    assert first['status'] == 'ok' and first['total'] == 130 and first['omitted'] == 0
    assert len(first['messages']) == 100 and first['next_offset'] == 100
    said, long = first['messages'][0], first['messages'][1]
    assert home not in said['text'] and 'B' * 40 not in said['text'] and not said['cut']
    assert long['cut'] and len(long['text']) == 20000
    last = _get(core, s['id'], offset=100).json()
    assert [m['text'] for m in last['messages']][-1] == 'turn 129' and last['next_offset'] is None


def test_a_session_that_grows_while_it_is_read_skips_no_message(core, tmp_path, monkeypatch):
    monkeypatch.setattr(service, 'TRANSCRIPT_TURNS', 120)
    turns = [('user', 'turn %d' % i) for i in range(150)]
    s = _register(core, tmp_path, turns=turns)
    first = _get(core, s['id'], offset=0).json()
    assert (first['offset'], first['omitted'], first['total']) == (30, 30, 150)
    FakeSessions('fake_a').write(s['provider_session_ref'],
                                 turns + [('user', 'turn %d' % i) for i in range(150, 160)])
    then = _get(core, s['id'], offset=first['next_offset']).json()
    said = [m['text'] for m in first['messages'] + then['messages']]
    assert said == ['turn %d' % i for i in range(30, 160)]


def test_a_registered_account_home_is_masked_wherever_it_is(core, tmp_path):
    home = str(tmp_path / 'Work-Home')
    assert _post(core, '/v1/accounts', {'harness_id': 'fake_a', 'label': 'Work',
                                        'auth_kind': 'api_key', 'home_ref': home}).status == 200
    s = _register(core, tmp_path, turns=[('assistant', 'read ' + home + ' now')])
    assert _get(core, s['id']).json()['messages'][0]['text'] == 'read its home now'


def test_a_claude_code_transcript_is_found_from_the_session_and_read(core, tmp_path):
    from claude_sessions import paths
    home = tmp_path / 'Claude-Home'
    account = _post(core, '/v1/accounts', {'harness_id': 'fake_a', 'label': 'Cc',
                                           'auth_kind': 'api_key', 'home_ref': str(home)})
    FakeSessions('fake_a').write('abc-123', [])     # a session is recorded only if it is there
    r = _post(core, '/v1/sessions', {'harness_id': 'fake_a', 'cwd': str(tmp_path),
                                     'account_id': account.json()['id'],
                                     'provider_session_ref': 'abc-123'})
    folder = home / 'projects' / paths.encode_component(str(tmp_path))
    folder.mkdir(parents=True)
    lines = [{'type': 'user', 'message': {'role': 'user', 'content': 'question'}},
             {'type': 'assistant', 'message': {'role': 'assistant', 'content': [
                 {'type': 'tool_use', 'name': 'Bash', 'input': {}},
                 {'type': 'text', 'text': 'answer'}]}}]
    (folder / 'abc-123.jsonl').write_text(''.join(json.dumps(x) + '\n' for x in lines),
                                          encoding='utf-8')
    core.core.api.sessions.adapters['fake_a'] = ClaudeCodeSessions()
    got = _get(core, r.json()['id']).json()
    assert got['status'] == 'ok', got
    assert [(m['role'], m['text']) for m in got['messages']] == [('user', 'question'),
                                                                ('assistant', 'answer')]


def test_a_private_key_begun_on_an_earlier_page_stays_masked(core, tmp_path):
    turns = [('user', 'hello')] * 99
    turns += [('user', '-----BEGIN PRIVATE KEY-----'), ('user', 'QUJD' * 16)]
    s = _register(core, tmp_path, turns=turns)
    assert 'QUJDQUJD' not in _get(core, s['id'], offset=100).body.decode()


def test_a_missing_transcript_says_it_is_gone_and_changes_nothing(core, tmp_path):
    s = _register(core, tmp_path)
    os.remove(FakeSessions('fake_a').path(s['provider_session_ref']))
    got = _get(core, s['id']).json()
    assert got['status'] == 'gone' and got['messages'] == [] and got['next_offset'] is None
    assert core.http('GET', '/v1/sessions/%s' % s['id']).json()['state'] == 'OPEN'
