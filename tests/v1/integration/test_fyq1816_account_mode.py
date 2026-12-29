"""From another device a text goes to a tool under "the account's own" permission mode only
when Archeus is certain that this mode asks (owner Q502). Every account folder and the
managed settings file are made-up ones in a temporary folder."""
import json
import logging
import os

import pytest

from archeus.harnesses import sessions as SA
from archeus.infra import folders
from claude_sessions import paths

from .test_fyq1794_permission_modes import X, _flag, phone, x  # noqa: F401  (fixtures)

PICK = ['default', 'plan']
SECRET = 'planted-marker-7f3a'        # no key's shape: no masking can hide it


def _named(mode):
    return json.dumps({'permissions': {'defaultMode': mode}})


def _file(x, where):
    enc = paths.encode_component(str(x.work))
    return {'account': x.cfg / 'settings.json',
            'managed': x.work.parent / 'no-managed.json',
            'launch': x.cfg / 'projects' / enc / 'claude-settings.json',
            'project': x.work / '.claude' / 'settings.json',
            'local': x.work / '.claude' / 'settings.local.json'}[where]


def _put(x, where, text):
    p = _file(x, where)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding='utf-8')


def _from_phone(x, phone, how):
    """A session of the account's own mode, then a text sent to it from the phone."""
    sid = x.start().json()['id']
    before = x.count()
    r = (x.resume(sid, phone, deliver_brief=True) if how == 'resume' else x.handoff(sid, phone))
    return r, x.count() - before


def _refused(r, started):
    assert r.status == 403 and started == 0, r.body
    detail = r.json()['detail']
    assert detail['pick'] == PICK, r.body
    assert 'this computer' in detail['why'], r.body


def _started(x, r, started, mode='default'):
    assert r.status == 200 and started == 1, r.body
    # said outright: a resumed conversation goes back to the mode it was last in, and a
    # source nobody read (a policy, a worktree's main checkout) could name another
    assert _flag(x.argv()) == mode and any('read ' in a for a in x.argv())


HOW = ['resume', 'handoff']


@pytest.mark.parametrize('how', HOW)
@pytest.mark.parametrize('where', ['account', 'managed', 'launch'])
@pytest.mark.parametrize('mode', ['default', 'plan'])
def test_an_account_that_asks_lets_the_text_through(x, phone, how, where, mode):
    _put(x, where, _named(mode))
    _started(x, *_from_phone(x, phone, how), mode)


@pytest.mark.parametrize('how', HOW)
def test_the_mode_said_at_this_start_is_not_kept(x, phone, how):
    _put(x, 'account', _named('plan'))
    r, started = _from_phone(x, phone, how)
    _started(x, r, started, 'plan')
    sid = r.json()['id']
    kept = x.tc.http('GET', '/v1/sessions/%s' % sid).json()
    assert kept['permission_mode'] is None
    assert x.resume(sid, deliver_brief=True).status == 200
    assert _flag(x.argv()) is None


@pytest.mark.parametrize('how', HOW)
def test_manual_is_another_word_for_default(x, phone, how):
    _put(x, 'account', _named('manual'))
    _started(x, *_from_phone(x, phone, how))


@pytest.mark.parametrize('how', HOW)
def test_no_mode_named_anywhere_is_not_certain(x, phone, how):
    _refused(*_from_phone(x, phone, how))
    _put(x, 'account', json.dumps({'permissions': {'allow': ['Read']}}))
    _refused(*_from_phone(x, phone, how))


@pytest.mark.parametrize('how', HOW)
@pytest.mark.parametrize('text', [
    _named('acceptEdits'), _named('auto'), _named('bypassPermissions'), _named('dontAsk'),
    _named(None), _named(['plan']), json.dumps({'permissions': ['plan']}),
    json.dumps({'permissions': None}), '{"permissions": ', '["plan"]',
    '{"permissions": {"defaultMode": "auto", "defaultMode": "plan"}}'],
    ids=['edits', 'auto', 'bypass', 'dont-ask', 'null', 'list-mode', 'list-block',
         'null-block', 'broken', 'not-an-object', 'repeated-key'])
def test_an_account_that_does_not_surely_ask_is_refused(x, phone, how, text):
    _put(x, 'account', text)
    _refused(*_from_phone(x, phone, how))


@pytest.mark.parametrize('how', HOW)
@pytest.mark.parametrize('where', ['account', 'managed', 'launch', 'project', 'local'])
@pytest.mark.parametrize('text', [_named('acceptEdits'), '{', '{"permissions": ["plan"]}'],
                         ids=['loose', 'broken', 'wrong-shape'])
def test_any_one_file_can_say_no(x, phone, how, where, text):
    _put(x, 'account', _named('default'))
    _put(x, 'managed', _named('default'))
    _put(x, where, text)
    _refused(*_from_phone(x, phone, how))


@pytest.mark.parametrize('how', HOW)
def test_a_file_that_cannot_be_read_is_not_certain(x, phone, how):
    _put(x, 'account', _named('default'))
    _file(x, 'local').mkdir(parents=True)        # a folder where the file is: it cannot be read
    _refused(*_from_phone(x, phone, how))


@pytest.mark.parametrize('how', HOW)
@pytest.mark.parametrize('where', ['folder', 'account', 'managed', 'launch', 'project', 'local'])
def test_what_leads_off_this_machine_is_not_looked_at(x, phone, monkeypatch, how, where):
    """The folder, or one file a link leads away: said by the guard, not by a real share."""
    _put(x, 'account', _named('default'))
    if where != 'folder':
        _put(x, where, _named('plan'))
    away = str(x.work if where == 'folder' else _file(x, where))
    real = folders.unlookable
    monkeypatch.setattr(folders, 'unlookable',
                        lambda p: 'network' if str(p) == away else real(p))
    _refused(*_from_phone(x, phone, how))


@pytest.mark.parametrize('how', HOW)
def test_a_project_file_alone_cannot_say_that_it_asks(x, phone, how):
    _put(x, 'project', _named('plan'))
    _put(x, 'local', _named('default'))
    _refused(*_from_phone(x, phone, how))
    _put(x, 'account', _named('default'))        # and two asking ones are no hindrance
    _started(x, *_from_phone(x, phone, how))


def test_a_folder_inside_a_repository_reads_the_repositorys_files_too(x, phone):
    _put(x, 'account', _named('default'))
    inner = x.work / 'src' / 'deep'
    inner.mkdir(parents=True)
    r = x.post('/v1/sessions', {'harness_id': 'claude_code', 'cwd': str(inner), 'launch': True,
                                'project_id': x.project})
    assert r.status == 200, r.body
    sid = r.json()['id']
    assert x.resume(sid, phone, deliver_brief=True).status == 200
    _put(x, 'project', _named('auto'))
    r = x.resume(sid, phone, deliver_brief=True)
    assert r.status == 403, r.body


def test_the_files_read_are_those_of_the_target_account(x, phone, tmp_path):
    other = tmp_path / 'other-home'
    other.mkdir()
    r = x.post('/v1/accounts', {'harness_id': 'claude_code', 'label': 'two',
                                'auth_kind': 'subscription_oauth', 'home_ref': str(other)})
    assert r.status == 200, r.body
    account = r.json()['id']
    _put(x, 'account', _named('default'))
    sid = x.start().json()['id']
    r = x.handoff(sid, phone, account_id=account)
    assert r.status == 403 and x.count() == 1, r.body
    (other / 'settings.json').write_text(_named('plan'), encoding='utf-8')
    r = x.handoff(sid, phone, account_id=account)
    assert r.status == 200 and x.count() == 2, r.body


def test_it_is_read_at_each_start_and_a_repeat_stays_a_repeat(x, phone):
    _put(x, 'account', _named('default'))
    sid = x.start().json()['id']
    x.opened(sid)
    body = {'request_id': 'r1', 'deliver_brief': True, 'idempotency_key': 'same'}
    path = '/v1/sessions/%s/resume' % sid
    first = phone._http('POST', path, body)
    assert first.status == 200 and x.count() == 2, first.body
    _put(x, 'account', _named('auto'))
    again = phone._http('POST', path, body)      # the same command: answered, not judged anew
    assert again.status == 200 and x.count() == 2, again.body
    r = x.resume(sid, phone, deliver_brief=True)
    assert r.status == 403 and x.count() == 2, r.body


@pytest.mark.parametrize('how', HOW)
@pytest.mark.parametrize('pick', PICK)
def test_the_person_can_pick_an_asking_mode_instead(x, phone, how, pick):
    _put(x, 'account', _named('auto'))
    sid = x.start().json()['id']
    r = (x.resume(sid, phone, deliver_brief=True, permission_mode=pick) if how == 'resume'
         else x.handoff(sid, phone, permission_mode=pick))
    assert r.status == 200 and _flag(x.argv()) == pick, r.body


@pytest.mark.parametrize('how', HOW)
def test_an_asking_mode_the_session_had_is_not_dropped_for_the_accounts(x, phone, how):
    _put(x, 'account', _named('default'))
    sid = x.start(permission_mode='plan').json()['id']
    r = (x.resume(sid, phone, deliver_brief=True, permission_mode='account') if how == 'resume'
         else x.handoff(sid, phone, permission_mode='account'))
    assert r.status == 403 and x.count() == 1, r.body


@pytest.mark.parametrize('how', HOW)
def test_on_this_computer_nothing_is_read_or_refused(x, monkeypatch, how):
    def read(*a):
        raise AssertionError('the settings were read for this computer')
    monkeypatch.setattr(SA.ClaudeCodeSessions, 'asks_first', read)
    _put(x, 'account', '{')
    sid = x.start().json()['id']
    r = x.resume(sid, deliver_brief=True) if how == 'resume' else x.handoff(sid)
    assert r.status == 200 and r.json()['launch']['launched'], r.body


def test_a_new_session_and_a_resume_without_a_text_are_as_before(x, phone, monkeypatch):
    def read(*a):
        raise AssertionError('the settings were read with no text to send')
    monkeypatch.setattr(SA.ClaudeCodeSessions, 'asks_first', read)
    _put(x, 'account', _named('auto'))
    sid = x.start(phone).json()['id']
    assert x.count() == 1
    r = x.resume(sid, phone)
    assert r.status == 200 and x.count() == 2, r.body


@pytest.mark.parametrize('how', HOW)
def test_a_tool_whose_default_cannot_be_read_is_refused_with_nothing_to_pick(x, phone, how):
    sid = x.start(harness='fake').json()['id']
    r = (x.resume(sid, phone, deliver_brief=True) if how == 'resume'
         else x.handoff(sid, phone, harness_id='fake'))
    assert r.status == 403 and x.count() == 1, r.body
    detail = r.json()['detail']
    assert 'pick' not in detail and 'this computer' in detail['why'], r.body
    assert 'manual' not in detail['why'], r.body


def test_nothing_but_the_mode_leaves_the_reader(x, phone, archeus_home, caplog):
    caplog.set_level(logging.DEBUG)
    caplog.set_level(logging.DEBUG, logger='archeus')
    keyed = {'env': {'ANTHROPIC_API_KEY': SECRET}, 'apiKeyHelper': SECRET,
             'permissions': {'defaultMode': 'default', 'allow': [SECRET]}}
    _put(x, 'account', json.dumps(keyed))
    answers = [_from_phone(x, phone, how)[0] for how in HOW]
    assert [r.status for r in answers] == [200, 200]
    for text in ('{"env": {"ANTHROPIC_API_KEY": "%s"' % SECRET, _named(SECRET)):
        _put(x, 'account', text)
        answers += [_from_phone(x, phone, how)[0] for how in HOW]
    assert [r.status for r in answers[2:]] == [403] * 4
    answers += [x.tc.http('GET', p) for p in ('/v1/sessions', '/v1/events?after=0&limit=500')]
    for r in answers:
        assert SECRET.encode() not in r.body, r.body
    assert SECRET not in caplog.text
    held = [os.path.join(d, f) for d, _dirs, files in os.walk(archeus_home) for f in files]
    assert any(f.endswith('.db') for f in held), held
    # a held lock cannot be read; sqlite locks its index of page numbers (-shm) while it writes
    for f in (f for f in held if not f.endswith(('.lock', '-shm'))):
        with open(f, 'rb') as fh:
            assert SECRET.encode() not in fh.read(), f
