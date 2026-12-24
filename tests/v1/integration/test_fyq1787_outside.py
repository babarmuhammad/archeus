"""Conversations started outside Archeus (fyq1787): listed from a registered
account's own folder and added as sessions. Every account folder here is a
temporary one the test made."""

import builtins
import json
import os
import subprocess
import sys

import pytest

from archeus.core import engine, ports, runtime
from archeus.core.sessions import service as SV
from archeus.harnesses import base
from archeus.harnesses.fake import FakeHarness
from archeus.harnesses.sessions import ClaudeCodeSessions, FakeSessions
from archeus.infra import folders
from claude_sessions import launch, paths

from v1.integration.test_execution_http import _post
from v1.integration.test_session_delete import _link_folder
from v1.judge.http import TempCore, request
from v1.judge.support import JudgeTerminal

SECRET = 'ghp_' + 'a1B2' * 9


class Claude(ClaudeCodeSessions):
    def discover(self):
        return base.HarnessInfo(self.id, True, None, 'claude')


def conversation(home, cwd, ref, text, mtime, **first):
    folder = home / 'projects' / paths.encode_component(str(cwd))
    folder.mkdir(parents=True, exist_ok=True)
    head = dict({'type': 'user', 'cwd': str(cwd), 'entrypoint': 'cli',
                 'message': {'role': 'user', 'content': text}}, **first)
    reply = {'type': 'assistant', 'message': {'role': 'assistant', 'content': [
        {'type': 'text', 'text': 'done'}]}}
    p = folder / ('%s.jsonl' % ref)
    p.write_text(json.dumps(head) + '\n' + json.dumps(reply) + '\n', encoding='utf-8')
    os.utime(p, (mtime, mtime))
    return p


def tree(root):
    return {os.path.relpath(os.path.join(d, n), root): open(os.path.join(d, n), 'rb').read()
            for d, _dirs, names in os.walk(root) for n in names}


class Rig:
    def __init__(self, tc, tmp_path):
        self.tc, self.tmp = tc, tmp_path
        self.home, self.work = tmp_path / 'account', tmp_path / 'work'
        subprocess.run(['git', 'init', '-q', str(self.work)], check=True)
        self.home.mkdir()
        r = _post(tc, '/v1/accounts', {'harness_id': 'claude_code', 'label': 'mine',
                                       'auth_kind': 'subscription_oauth', 'home_ref': str(self.home)})
        assert r.status == 200, r.body
        self.account = r.json()['id']
        r = _post(tc, '/v1/projects', {'name': 'one', 'root_paths': [str(self.work)]})
        assert r.status == 200, r.body
        self.project = r.json()['project']['id']

    def make(self, ref, text='Fix the lamp', mtime=1_700_000_000, cwd=None, **first):
        return conversation(self.home, cwd or self.work, ref, text, mtime, **first)

    def listing(self, query='', **kw):
        r = self.tc.http('GET', '/v1/accounts/%s/conversations%s' % (self.account, query), **kw)
        assert r.status == 200, r.body
        return r.json()

    def refs(self, query=''):
        return [c['ref'] for c in self.listing(query)['conversations']]

    def add(self, ref, project=True, **kw):
        body = {'harness_id': 'claude_code', 'account_id': self.account,
                'provider_session_ref': ref}
        if project:
            body['project_id'] = self.project
        return _post(self.tc, '/v1/sessions', body, **kw)

    def token(self, *scopes):
        code = self.tc.http('POST', '/v1/devices/launch/code',
                            body={'scopes': list(scopes)}).json()['code']
        return request(self.tc.base_url, 'POST', '/v1/devices/launch/redeem',
                       body={'code': code, 'platform': 'web'}).json()['token']


@pytest.fixture
def x(archeus_home, tmp_path):
    terminal = JudgeTerminal(archeus_home)
    tc = TempCore(archeus_home, ports=runtime.Ports(
        brain=ports.FixedPlanBrain(engine.SKELETON_PLAN), executors=[FakeHarness()],
        sessions=[Claude(), FakeSessions('fake_a')], terminal=terminal)).start()
    rig = Rig(tc, tmp_path)
    rig.terminal = terminal
    yield rig
    tc.stop()


def test_it_lists_what_has_no_record_newest_first(x):
    x.make('older', 'Older one', 1_700_000_000)
    x.make('newer', 'Newer one', 1_700_000_900)
    x.make('known', 'Already here', 1_700_000_500)
    assert x.add('known').status == 200
    got = x.listing()
    assert [c['ref'] for c in got['conversations']] == ['newer', 'older']
    first = got['conversations'][0]
    assert (first['title'], first['project_id'], first['folder_gone']) == (
        'Newer one', x.project, False)
    assert first['last_used'].startswith('2023-11-14') and first['folder'].endswith('work')
    assert (got['status'], got['next_offset'], got['cut'], got['deleted']) == ('ok', None, False, 0)
    assert x.refs('?q=OLDER') == ['older'] and x.refs('?q=nothing') == []
    assert x.refs('?folder=WORK') == ['newer', 'older'] and x.refs('?folder=elsewhere') == []


def test_own_calls_subagent_files_and_empty_files_are_left_out(x):
    mine = x.make('mine')
    x.make('sdk', entrypoint='sdk-cli')
    x.make('headless', 'Do this <!-- archeus:headless -->')
    x.make('agent-1a2b', isSidechain=True)
    x.make('side', isSidechain=True)
    (mine.parent / 'mine' / 'subagents').mkdir(parents=True)
    (mine.parent / 'mine' / 'subagents' / 'deep.jsonl').write_bytes(mine.read_bytes())
    (mine.parent / 'empty.jsonl').write_text('', encoding='utf-8')
    (mine.parent / 'bare.jsonl').write_text(json.dumps({'type': 'mode', 'cwd': str(x.work)}),
                                            encoding='utf-8')
    assert x.refs() == ['mine']
    for ref in ('sdk', 'headless', 'agent-1a2b', 'side', 'deep', 'empty', 'bare'):
        assert x.add(ref).status in (400, 409), ref


def test_a_link_out_of_the_account_folder_and_a_crafted_reference_are_refused(x):
    elsewhere = x.tmp / 'elsewhere'
    other = x.tmp / 'other-work'
    other.mkdir()
    conversation(elsewhere, other, 'outside', 'Not yours', 1_700_000_000)
    (x.home / 'projects').mkdir()
    name = paths.encode_component(str(other))
    _link_folder(x.home / 'projects' / name, elsewhere / 'projects' / name)
    x.make('mine')
    got = x.listing()
    assert [c['ref'] for c in got['conversations']] == ['mine'] and got['links'] == 1
    for ref in ('outside', '../mine', '..\\mine', 'mine:stream', 'mine.jsonl', 'nothing', '..'):
        r = x.add(ref, project=False)
        assert r.status in (400, 409), (ref, r.body)
    assert x.tc.http('GET', '/v1/sessions').json()['sessions'] == []
    if sys.platform != 'win32':
        target = x.make('target')
        os.symlink(target, target.parent / 'alias.jsonl')
        assert 'alias' not in x.refs()


def test_a_reference_the_account_does_not_hold_is_refused_with_a_folder_too(x):
    r = _post(x.tc, '/v1/sessions', {'harness_id': 'claude_code', 'account_id': x.account,
                                     'cwd': str(x.work), 'project_id': x.project,
                                     'provider_session_ref': 'nothing'})
    assert r.status in (400, 409), r.body
    assert x.tc.http('GET', '/v1/sessions').json()['sessions'] == []


def test_a_conversation_with_a_subagents_turn_in_it_is_still_listed(x):
    p = x.make('mine')
    side = {'type': 'assistant', 'isSidechain': True, 'cwd': str(x.work),
            'message': {'role': 'assistant', 'content': [{'type': 'text', 'text': 'sub'}]}}
    with open(p, 'a', encoding='utf-8') as f:
        f.write(json.dumps(side) + '\n')
    assert x.refs() == ['mine']


@pytest.mark.skipif(os.name != 'nt', reason='UNC paths are Windows ones')
def test_a_folder_on_a_share_is_never_offered(tmp_path):
    # only the file's text is read here: nothing looks at the folder it names
    for i, cwd in enumerate(('\\\\host\\share', '\\/host/share', '/\\host\\share')):
        p = conversation(tmp_path / str(i), cwd, 'abc', 'hello there', 1_700_000_000)
        assert Claude().head(str(p)) is None, cwd


def test_secrets_and_user_names_in_titles_and_folders_are_masked(x):
    x.make('s', 'use %s in C:/Users/somebody/notes' % SECRET)
    got = x.listing()
    said = json.dumps(got)
    assert got['conversations'] and SECRET not in said and 'somebody' not in said
    assert str(x.home) not in said
    r = x.add('s')
    assert r.status == 200 and SECRET not in r.json()['title'] and 'somebody' not in r.json()['title']


def test_the_bound_is_said_and_the_list_comes_in_pages(x, monkeypatch):
    for i in range(102):
        x.make('c%03d' % i, 'number %d' % i, 1_700_000_000 + i)
    got = x.listing()
    assert len(got['conversations']) == 100 and got['next_offset'] == 100 and not got['cut']
    rest = x.listing('?offset=100')
    assert [c['ref'] for c in rest['conversations']] == ['c001', 'c000']
    assert rest['next_offset'] is None
    monkeypatch.setattr(SV, 'OUTSIDE_FILES', 5)
    got = x.listing()
    assert got['cut'] and len(got['conversations']) == 5


def test_adding_makes_one_record_and_leaves_the_account_folder_as_it_was(x, monkeypatch):
    # the last step builds a launch line; no coding tool need be installed for it
    monkeypatch.setattr(launch, 'get_claude_exe', lambda: 'claude')
    sub = x.work / 'sub'
    sub.mkdir()
    x.make('abc', 'Trim the sails', cwd=sub)
    before = tree(x.home)
    r = x.add('abc')
    assert r.status == 200, r.body
    s = r.json()
    assert (s['project_id'], s['cwd'], s['account_id'], s['mode'], s['title']) == (
        x.project, str(sub), x.account, 'manual', 'Trim the sails')
    assert s['last_active_at'].startswith('2023-11-14')
    again = x.add('abc')
    assert again.status == 200 and again.json()['id'] == s['id']
    assert len(x.tc.http('GET', '/v1/sessions').json()['sessions']) == 1
    assert x.refs() == [] and x.terminal.launches() == []
    assert tree(x.home) == before
    r = _post(x.tc, '/v1/sessions/%s/resume' % s['id'], {'request_id': 'r1'})
    assert r.status == 200 and r.json()['launch']['launched'], r.body


def test_a_deleted_one_is_left_out_said_and_comes_back_only_when_pressed(x):
    p = x.make('abc')
    sid = x.add('abc').json()['id']
    kept = p.read_bytes()
    assert _post(x.tc, '/v1/sessions/%s/close' % sid).status == 200
    version = x.tc.http('GET', '/v1/sessions/%s' % sid).json()['version']
    os.utime(p, (1_700_000_000, 1_700_000_000))
    r = _post(x.tc, '/v1/sessions/%s/delete' % sid, {'expected_version': version})
    assert r.status == 200, r.body
    p.write_bytes(kept)                                  # the file is back, from a backup say
    got = x.listing()
    assert got['conversations'] == [] and got['deleted'] == 1
    assert [c['ref'] for c in x.listing('?deleted=1')['conversations']] == ['abc']
    again = x.add('abc')
    assert again.status == 200 and again.json()['id'] != sid


def test_without_control_it_is_403(x):
    x.make('abc')
    token = x.token('observe')
    path = '/v1/accounts/%s/conversations' % x.account
    assert x.tc.http('GET', path, token=token).status == 403
    assert x.add('abc', token=token).status == 403


def test_a_folder_in_no_project_is_added_by_an_admin_only(x):
    loose = x.tmp / 'loose'
    loose.mkdir()
    x.make('abc', cwd=loose)
    assert x.listing()['conversations'][0]['project_id'] is None
    assert x.add('abc', project=False, token=x.token('observe', 'control')).status == 403
    r = x.add('abc', project=False)
    assert r.status == 200 and r.json()['project_id'] is None, r.body


def test_a_folder_that_is_gone_is_said_added_and_not_resumed(x):
    gone = x.work / 'gone'
    x.make('abc', cwd=gone)
    (got,) = x.listing()['conversations']
    assert got['folder_gone'] and got['project_id'] == x.project
    r = x.add('abc')
    assert r.status == 200, r.body
    sid = r.json()['id']
    r = _post(x.tc, '/v1/sessions/%s/resume' % sid, {'request_id': 'r1'})
    assert r.status == 409 and 'folder is no longer there' in r.body.decode(), r.body
    assert x.terminal.launches() == []


def test_a_tool_that_cannot_list_and_an_account_folder_that_is_not_there(x):
    for label, harness, home, status in (('other', 'fake_a', x.home, 'unsupported'),
                                         ('away', 'claude_code', x.tmp / 'away', 'no_folder')):
        r = _post(x.tc, '/v1/accounts', {'harness_id': harness, 'label': label,
                                         'auth_kind': 'subscription_oauth', 'home_ref': str(home)})
        assert r.status == 200, r.body
        x.account = r.json()['id']
        assert x.listing()['status'] == status
    r = x.tc.http('GET', '/v1/accounts/acc_%s/conversations' % ('0' * 26))
    assert r.status == 404, r.body


# ── what a review found ──

WINDOWS = pytest.mark.skipif(os.name != 'nt', reason='drive letters are Windows ones')


def record(x, ref, cwd, **kw):
    return _post(x.tc, '/v1/sessions', dict({'harness_id': 'claude_code', 'cwd': str(cwd),
                                             'provider_session_ref': ref}, **kw))


def records(x):
    return x.tc.http('GET', '/v1/sessions').json()['sessions']


def second_account(x, label='other'):
    home = x.tmp / label
    home.mkdir()
    r = _post(x.tc, '/v1/accounts', {'harness_id': 'claude_code', 'label': label,
                                     'auth_kind': 'subscription_oauth', 'home_ref': str(home)})
    assert r.status == 200, r.body
    return home, r.json()['id']


def test_a_first_record_over_a_megabyte_is_still_listed(x):
    x.make('big', 'Look at this screenshot ' + 'A' * (3 * 1024 * 1024))
    (got,) = x.listing()['conversations']
    assert got['title'].startswith('Look at this screenshot')
    assert x.add('big').status == 200


def test_a_long_opening_text_is_cut_before_anything_masks_it(x):
    p = x.make('long', 'Look ' + 'word ' * 600_000)
    title, _cwd = Claude().head(str(p))
    assert len(title) <= 4000


@WINDOWS
def test_a_folder_in_another_letter_case_is_listed_and_added(x):
    cwd = str(x.work)
    p = x.make('abc')
    text = p.read_text(encoding='utf-8').replace(json.dumps(cwd)[1:-1],
                                                json.dumps(cwd[0].swapcase() + cwd[1:])[1:-1])
    p.write_text(text, encoding='utf-8')
    assert x.refs() == ['abc']
    assert x.add('abc').status == 200


def test_one_name_in_two_folders_is_one_row_and_the_add_takes_that_one(x):
    newer = x.work / 'newer'
    newer.mkdir()
    x.make('dup', 'The older one', 1_700_000_000)
    x.make('dup', 'The newer one', 1_700_000_900, cwd=newer)
    (got,) = x.listing()['conversations']
    assert got['title'] == 'The newer one'
    r = x.add('dup')
    assert r.status == 200 and r.json()['cwd'] == str(newer), r.body


def test_a_newer_copy_that_is_no_conversation_of_its_folder_does_not_hide_one(x):
    p = x.make('dup', 'The real one', 1_700_000_000)
    copy = x.home / 'projects' / 'copied-here'
    copy.mkdir()
    (copy / 'dup.jsonl').write_bytes(p.read_bytes())
    assert x.refs() == ['dup']
    assert x.add('dup').json()['cwd'] == str(x.work)


def test_the_same_reference_in_two_accounts_is_said_not_answered_with_the_others(x):
    x.make('abc')
    mine = x.add('abc').json()
    home, other = second_account(x)
    conversation(home, x.work, 'abc', 'The same', 1_700_000_000)
    first, x.account = x.account, other
    (got,) = x.listing()['conversations']
    assert got['held_by'] == 'mine'
    r = x.add('abc')
    assert r.status == 409 and 'mine' in r.json()['detail']['why'], r.body
    assert [s['id'] for s in records(x)] == [mine['id']]
    x.account = first
    assert x.listing()['conversations'] == [] and x.add('abc').json()['id'] == mine['id']


def test_an_empty_reference_is_no_reference(x):
    r = record(x, '', x.work, project_id=x.project)
    assert r.status == 200 and r.json()['provider_session_ref'] is None, r.body


def test_a_reference_with_neither_folder_nor_account_is_refused(x, monkeypatch):
    default = x.tmp / 'unregistered'
    conversation(default, x.work, 'abc', 'Not registered', 1_700_000_000)
    monkeypatch.setattr(Claude, '_home', lambda self, home: home or str(default))
    r = _post(x.tc, '/v1/sessions', {'harness_id': 'claude_code', 'project_id': x.project,
                                     'provider_session_ref': 'abc'})
    assert r.status == 400 and 'account' in r.json()['detail']['why'], r.body
    assert records(x) == []


def test_a_retry_after_the_conversation_went_on_is_the_same_answer(x):
    p = x.make('abc')
    body = {'harness_id': 'claude_code', 'account_id': x.account, 'project_id': x.project,
            'provider_session_ref': 'abc', 'idempotency_key': 'press-1'}
    first = _post(x.tc, '/v1/sessions', body)
    assert first.status == 200, first.body
    with open(p, 'a', encoding='utf-8') as f:
        f.write(json.dumps({'type': 'ai-title', 'title': 'A new name'}) + '\n')
    again = _post(x.tc, '/v1/sessions', body)
    assert again.status == 200 and again.json()['id'] == first.json()['id'], again.body


def test_an_add_the_scan_did_not_reach_says_so(x, monkeypatch):
    x.make('a', mtime=1_700_000_000)
    x.make('b', mtime=1_700_000_900)
    monkeypatch.setattr(SV, 'OUTSIDE_FILES', 0)
    r = x.add('a')
    assert r.status == 409 and 'too many' in r.json()['detail']['why'], r.body


def free_drive():
    """A drive letter nothing is mounted on, from the system's bitmask: no drive is asked."""
    import ctypes
    used = ctypes.windll.kernel32.GetLogicalDrives()
    return next(c for c in 'QRSTUVWXYZ' if not used & 1 << (ord(c) - ord('A')))


def forbid(monkeypatch, away, *, link=None):
    """Every call that would look past *away* (a test on the path's text) records and raises."""
    touched = []

    def guard(module, name, test):
        real = getattr(module, name)

        def call(*args, **kw):
            path = args[0] if args else kw.get('path', '.')
            if isinstance(path, (str, os.PathLike)) and test(os.path.normcase(os.fspath(path))):
                touched.append((name, os.fspath(path)))
                raise AssertionError('looked at %s with %s' % (path, name))
            return real(*args, **kw)
        monkeypatch.setattr(module, name, call)
    for module, names in ((os, ('stat', 'scandir', 'listdir', 'open', 'access')),
                          (os.path, ('realpath', 'isdir', 'exists', 'getsize')),
                          (builtins, ('open',))):
        for name in names:
            guard(module, name, away)
    # a link itself may be read about; nothing under it
    under = (lambda p: p.startswith(link + os.sep)) if link else away
    guard(os, 'lstat', under)
    guard(os, 'readlink', under)
    return touched


@WINDOWS
def test_a_folder_on_a_mapped_network_drive_is_listed_and_never_looked_at(x, monkeypatch):
    letter = free_drive()
    monkeypatch.setattr(folders, '_remote', lambda drive: drive.upper() == letter + ':')
    conversation(x.home, letter + ':\\team\\proj', 'abc', 'On the share', 1_700_000_000)
    touched = forbid(monkeypatch, lambda p: p.startswith(letter.lower() + ':'))
    (got,) = x.listing()['conversations']
    assert got['folder_unchecked'] and not got['folder_gone']
    r = x.add('abc')                    # in no project's folder, and said without looking
    assert r.status == 400 and 'outside the project' in r.json()['detail']['why'], r.body
    r = x.add('abc', project=False)
    assert r.status == 200, r.body
    monkeypatch.setattr(x.tc.core.sessions, '_launch', lambda *a: {'launched': True})
    r = _post(x.tc, '/v1/sessions/%s/resume' % r.json()['id'], {'request_id': 'r1'})
    assert r.status == 200, r.body
    assert touched == []


def test_a_link_in_projects_that_leads_to_a_share_is_never_followed(x, monkeypatch):
    other = x.tmp / 'other-work'
    other.mkdir()
    elsewhere = x.tmp / 'elsewhere'
    conversation(elsewhere, other, 'far', 'Far away', 1_700_000_000)
    x.make('mine')
    name = paths.encode_component(str(other))
    link = x.home / 'projects' / name
    _link_folder(link, elsewhere / 'projects' / name)
    at = os.path.normcase(str(link))
    real = folders._target
    monkeypatch.setattr(folders, '_target', lambda p: '\\\\host\\share'
                        if os.path.normcase(p) == at else real(p))
    touched = forbid(monkeypatch, lambda p: p == at or p.startswith(at + os.sep), link=at)
    got = x.listing()
    assert [c['ref'] for c in got['conversations']] == ['mine'] and got['links'] == 1
    r = record(x, 'far', other, account_id=x.account)
    assert r.status in (400, 409), r.body
    assert touched == []
