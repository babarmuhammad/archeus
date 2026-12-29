"""P22 (inventory row 12): the saved file versions of a session — the list, and
the diff of one file between two of them. Read-only, `control`, redacted."""

import json
import os
import time

from archeus.core.sessions import service
from archeus.harnesses.sessions import ClaudeCodeSessions, FakeSessions
from claude_sessions import checkpoints, paths

from v1.integration.test_execution_http import _observe_token, _post
from v1.integration.test_sessions_http import _register, core  # noqa: F401

SECRET = 'sk-ant-api03-' + 'Q' * 40
BOT = '12345678:' + 'b' * 35
WRAPPED = 'Zx9' + 'w' * 20
KEYBODY = 'MIIB' + 'k' * 40


def saved(tc, tmp_path, files, ref='abc-123', home='Claude-Home'):
    """A session of a Claude Code account under *tmp_path* that edited *files*
    ({name: [contents of v1, v2, …]}); the account folder is one this test made."""
    home = tmp_path / home
    cwd = tmp_path / 'work'
    cwd.mkdir(exist_ok=True)
    account = _post(tc, '/v1/accounts', {'harness_id': 'fake_a', 'label': ref,
                                         'auth_kind': 'api_key', 'home_ref': str(home)})
    # recorded under the fake adapter: Claude Code's, which an earlier call put in, says the
    # tool is not installed on a computer without Claude Code
    tc.core.api.sessions.adapters['fake_a'] = fake = FakeSessions('fake_a')
    fake.write(ref, [])
    folder = home / 'projects' / paths.encode_component(str(cwd))
    folder.mkdir(parents=True, exist_ok=True)
    (folder / ('%s.jsonl' % ref)).write_text('', encoding='utf-8')
    r = _post(tc, '/v1/sessions', {'harness_id': 'fake_a', 'cwd': str(cwd),
                                   'account_id': account.json()['id'],
                                   'provider_session_ref': ref})
    assert r.status == 200, r.json()
    lines, store = [], home / 'file-history' / ref
    store.mkdir(parents=True)
    for at, (name, versions) in enumerate(files.items()):
        path = str(cwd / name)
        lines.append({'type': 'assistant', 'message': {'role': 'assistant', 'content': [
            {'type': 'tool_use', 'name': 'Edit', 'input': {'file_path': path}}]}})
        for n, text in enumerate(versions, 1):
            snap = store / ('%s@v%d' % (checkpoints._key(path), n))
            snap.write_bytes(text.encode('utf-8') if isinstance(text, str) else text)
            os.utime(snap, (1000 + at * 100 + n,) * 2)
    (folder / ('%s.jsonl' % ref)).write_text(''.join(json.dumps(x) + '\n' for x in lines),
                                             encoding='utf-8')
    tc.core.api.sessions.adapters['fake_a'] = adapter = ClaudeCodeSessions()
    # the folder Core will read is this test's own, never a real account folder
    assert adapter.versions_home(tc.core.sessions._session(r.json()['id'])[1]) == str(home)
    return r.json()['id'], store


def listed(tc, sid, **kw):
    return tc.http('GET', '/v1/sessions/%s/file-versions' % sid, **kw)


def diff(tc, sid, fid, a, b, **kw):
    return tc.http('GET', '/v1/sessions/%s/file-versions/diff?file=%s&from_v=%s&to_v=%s'
                   % (sid, fid, a, b), **kw)


def texts(got):
    return [(x['kind'], x['text']) for x in got.json()['lines']]


def test_list_and_diff_of_a_file_with_three_versions(core, tmp_path):
    sid, store = saved(core, tmp_path, {'older.txt': ['o\n'], 'src/a.py': ['one\n', 'one\ntwo\n',
                                                                          'one\n-- x\n']})
    before = {p.name: p.read_bytes() for p in store.iterdir()}
    got = listed(core, sid).json()
    assert got['status'] == 'ok' and got['recognised'] and got['orphans'] == 0
    new, old = got['files']                                     # newest first
    assert (new['name'], old['name']) == ('src/a.py', 'older.txt')
    assert [v['v'] for v in new['versions']] == [1, 2, 3]
    assert new['versions'][2]['mtime'] == 1103
    d = diff(core, sid, new['id'], 2, 3)
    assert d.json()['status'] == 'ok'
    assert [k for k, _ in texts(d)] == ['hunk', 'context', 'del', 'add']
    assert texts(d)[2:] == [('del', 'two'), ('add', '-- x')]
    assert ('add', 'two') in texts(diff(core, sid, new['id'], 1, 2))
    assert {p.name: p.read_bytes() for p in store.iterdir()} == before


def test_only_what_the_list_holds_is_served(core, tmp_path):
    sid, _ = saved(core, tmp_path, {'a.txt': ['x\n', 'y\n']})
    other, _ = saved(core, tmp_path, {'a.txt': ['p\n', 'q\n']}, ref='def-456', home='Other-Home')
    fid = listed(core, sid).json()['files'][0]['id']
    theirs = listed(core, other).json()['files'][0]['id']
    assert fid != theirs
    for file, a, b in (('0' * len(fid), 1, 2), (theirs, 1, 2), (fid, 1, 9), (fid, 0, 2),
                       ('a.txt', 1, 2), ('..%2F..%2Fa.txt', 1, 2)):
        assert diff(core, sid, file, a, b).status == 404, (file, a, b)
    for a in ('x', '-1', '1_0', ''):
        assert diff(core, sid, fid, a, 2).status == 400, a


def test_no_secret_of_a_changed_line_leaves_core(core, tmp_path):
    home = '/home/someone'
    old = ('a\nkey = %s\n%s\n-----BEGIN PRIVATE KEY-----\n%s\n%s\n%s\n%s\nAAAA\n'
           '-----END PRIVATE KEY-----\npassword:\n%s\nat %s/x\n'
           % (SECRET, BOT, KEYBODY, KEYBODY, KEYBODY, KEYBODY, WRAPPED, home))
    new = old.replace('AAAA', 'BBBB').replace(SECRET, SECRET[:-4] + 'RRRR') \
             .replace(BOT + '\n', '').replace(WRAPPED, WRAPPED + 'q').replace('a\n', 'b\n', 1)
    sid, _ = saved(core, tmp_path, {'conf': [old, new]})
    fid = listed(core, sid).json()['files'][0]['id']
    got = diff(core, sid, fid, 1, 2)
    assert got.json()['status'] == 'ok' and ('add', 'b') in texts(got)
    body = json.dumps(got.json())
    for leaked in (SECRET[14:30], 'b' * 20, KEYBODY[:20], 'w' * 12, home, 'BBBB'):
        assert leaked not in body, leaked


def test_a_change_only_inside_a_masked_value_says_so(core, tmp_path):
    sid, _ = saved(core, tmp_path, {'conf': [SECRET + '\n', SECRET[:-4] + 'RRRR\n']})
    fid = listed(core, sid).json()['files'][0]['id']
    got = diff(core, sid, fid, 1, 2).json()
    assert got['lines'] == [] and got['masked_only'] is True
    same = diff(core, sid, fid, 2, 2).json()
    assert same['lines'] == [] and same['masked_only'] is False


def test_a_large_file_is_bounded_and_says_so(core, tmp_path, monkeypatch):
    sid, _ = saved(core, tmp_path, {'big': ['', 'y' * 5000 + '\n' + 'z\n' * 30]})
    fid = listed(core, sid).json()['files'][0]['id']
    monkeypatch.setattr(service, 'DIFF_SHOWN', 10)
    got = diff(core, sid, fid, 1, 2).json()
    assert len(got['lines']) == 10 and got['omitted'] == 22 and got['cut_lines'] == 1
    assert max(len(x['text']) for x in got['lines']) == service.DIFF_LINE_CHARS
    monkeypatch.setattr(service, 'DIFF_BYTES', 100)
    got = diff(core, sid, fid, 1, 2).json()
    assert got['status'] == 'too_large' and got['lines'] == []
    monkeypatch.setattr(service, 'DIFF_BYTES', 10**6)
    monkeypatch.setattr(service, 'DIFF_INPUT_LINES', 5)
    assert diff(core, sid, fid, 1, 2).json()['status'] == 'too_large'


def test_a_binary_file_is_not_shown(core, tmp_path):
    sid, _ = saved(core, tmp_path, {'u16': [SECRET.encode('utf-16-le'), b'x\n']})
    fid = listed(core, sid).json()['files'][0]['id']
    got = diff(core, sid, fid, 1, 2).json()
    assert got['status'] == 'binary' and got['lines'] == []


def test_versions_nobody_can_name_show_no_contents(core, tmp_path):
    sid, store = saved(core, tmp_path, {'a.txt': ['x\n']})
    for p in list(store.iterdir()):
        p.rename(store / ('0123456789abcdef@' + p.name.split('@')[1]))
    got = listed(core, sid).json()
    assert got['status'] == 'ok' and got['recognised'] is False
    assert got['files'] == [] and got['orphans'] == 1


def test_no_versions_no_folder_and_a_tool_that_saves_none(core, tmp_path):
    plain = _register(core, tmp_path)                                # the fake harness
    assert listed(core, plain['id']).json()['status'] == 'unsupported'
    sid, store = saved(core, tmp_path, {})
    got = listed(core, sid).json()
    assert got['status'] == 'ok' and got['files'] == [] and got['recognised']
    gone, _ = saved(core, tmp_path, {}, ref='def-456', home='Gone-Home')
    os.rename(tmp_path / 'Gone-Home', tmp_path / 'Moved-Home')
    assert listed(core, gone).json()['status'] == 'no_folder'


def test_saved_versions_are_not_read_without_control(core, tmp_path):
    sid, _ = saved(core, tmp_path, {'a.txt': ['x\n', 'y\n']})
    fid = listed(core, sid).json()['files'][0]['id']
    token = _observe_token(core)
    for got in (listed(core, sid, token=token), diff(core, sid, fid, 1, 2, token=token)):
        assert got.status == 403 and got.json()['detail']['scope'] == 'control'


def test_a_secret_on_the_line_after_another_secret_does_not_leave_core(core, tmp_path):
    # the name on the second line must not be taken for the tail of the first value
    env = ('password: first%s\nsecret: s3cr3tvalue99\n%s\n%s\nend %%d\n' % ('x' * 8, SECRET, BOT))
    sid, _ = saved(core, tmp_path, {'.env': ['top\n' + env % 1, 'new top\n' + env % 2]})
    fid = listed(core, sid).json()['files'][0]['id']
    got = diff(core, sid, fid, 1, 2)
    assert got.json()['status'] == 'ok' and ('add', 'new top') in texts(got)
    whole = json.dumps([diff(core, sid, fid, 1, 2).json(), got.json()])
    for leaked in ('s3cr3tvalue99', 'b' * 8, SECRET[14:30]):
        assert leaked not in whole, leaked


def test_a_file_of_repeated_lines_is_compared_in_bounded_time(core, tmp_path):
    sid, _ = saved(core, tmp_path, {'x': ['x\n' * 3000, 'x\ny\n' * 1500]})
    fid = listed(core, sid).json()['files'][0]['id']
    start = time.process_time()
    got = diff(core, sid, fid, 1, 2).json()
    assert time.process_time() - start < 20 and got['status'] == 'ok'
    # past the bound the diff is coarse and still whole: a line kept in both counts once
    assert 3000 < len(got['lines']) + got['omitted'] <= 6001


def test_a_long_ordinary_file_is_compared_line_by_line():
    from claude_sessions import checkpoints
    # repeated blank lines and braces make the work larger than the lines
    old = [('' if i % 7 == 0 else '}' if i % 17 == 0 else '    return None' if i % 23 == 0
            else 'line %d' % i) for i in range(6000)]
    new = [x + ' changed' if i % 60 == 1 else x for i, x in enumerate(old)]
    start = time.process_time()
    got = [o for o in checkpoints._matcher(old, new).get_opcodes() if o[0] != 'equal']
    assert sum(o[2] - o[1] for o in got) == 100 and time.process_time() - start < 20


def test_a_path_the_transcript_names_is_never_looked_up(core, tmp_path, monkeypatch):
    sid, store = saved(core, tmp_path, {'a.txt': ['x\n', 'y\n']})
    named = ['\\\\no-such-host\\share\\Users\\bobby\\u.txt', '/c/Users/bobby/z.txt',
             'D:\\x\\projects\\C--Users-bobby-work\\memory\\M.md', '/srv/projects/home-page/i.ts']
    transcript = next((tmp_path / 'Claude-Home' / 'projects').glob('*/*.jsonl'))
    with transcript.open('a', encoding='utf-8') as out:
        for path in named:
            (store / ('%s@v1' % checkpoints._key(path))).write_bytes(b'x\n')
            out.write(json.dumps({'message': {'content': [{
                'type': 'tool_use', 'name': 'Edit', 'input': {'file_path': path}}]}}) + '\n')

    def refuse(real):
        def look(path, *a, **kw):
            assert os.fspath(path) not in named, path
            return real(path, *a, **kw)
        return look
    for name in ('realpath', 'exists', 'isfile'):
        monkeypatch.setattr(os.path, name, refuse(getattr(os.path, name)))
    monkeypatch.setattr(os, 'stat', refuse(os.stat))
    got = listed(core, sid)
    assert got.status == 200 and len(got.json()['files']) == 5
    names = [f['name'] for f in got.json()['files']]
    assert 'a.txt' in names and '/srv/projects/home-page/i.ts' in names
    assert 'bobby' not in json.dumps(got.json())


def test_changed_line_endings_are_said_once(core, tmp_path):
    sid, _ = saved(core, tmp_path, {'e': ['a\r\nb\r\n', 'a\nb\n', 'a\nc\n', 'a\rb\r']})
    fid = listed(core, sid).json()['files'][0]['id']
    only = diff(core, sid, fid, 1, 2).json()
    assert only['lines'] == [] and only['line_endings_changed'] and not only['masked_only']
    both = diff(core, sid, fid, 1, 3)
    assert both.json()['line_endings_changed']
    assert [x for x in texts(both) if x[0] in ('add', 'del')] == [('del', 'b'), ('add', 'c')]
    assert not diff(core, sid, fid, 2, 3).json()['line_endings_changed']
    assert diff(core, sid, fid, 2, 4).json()['line_endings_changed']


def test_line_endings_that_only_changed_places_are_said(core, tmp_path):
    sid, _ = saved(core, tmp_path, {'e': ['a\r\nb\n', 'a\nb\r\n', 'a\nb\r\nc\n']})
    fid = listed(core, sid).json()['files'][0]['id']
    moved = diff(core, sid, fid, 1, 2).json()
    assert moved['lines'] == [] and moved['line_endings_changed'] and not moved['masked_only']
    # a line that was added brings its own ending: that is no change of the others
    assert not diff(core, sid, fid, 2, 3).json()['line_endings_changed']


def test_bytes_that_are_no_text_are_not_called_equal(core, tmp_path):
    sid, _ = saved(core, tmp_path, {'latin': [b'caf\xe9\n', b'caf\xe8\n']})
    fid = listed(core, sid).json()['files'][0]['id']
    assert diff(core, sid, fid, 1, 2).json()['status'] == 'binary'


def test_a_transcript_that_went_away_is_said(core, tmp_path):
    sid, _ = saved(core, tmp_path, {'a.txt': ['x\n', 'y\n']})
    fid = listed(core, sid).json()['files'][0]['id']
    next((tmp_path / 'Claude-Home' / 'projects').glob('*/*.jsonl')).unlink()
    got = diff(core, sid, fid, 1, 2)
    assert got.status == 200 and got.json()['status'] == 'gone'
