"""fyq1773: a project's CLAUDE.md through the API, by part with its cost."""
import hashlib
import json
import os
import random
import subprocess
import sys
import time
import types

import pytest

from archeus.core.application import errors, instructions
from archeus.core.domain import ids
from claude_sessions import claude_md, config
from v1.judge.http import TempCore, request

CANARY = 'KINGFISHER-7731'
AUTO = '<!-- AUTOGEN:START -->\ntree\n<!-- AUTOGEN:END -->'
MEM = '<!-- ARCHEUS:MEMORY:START -->\r\nrecalled\r\n<!-- ARCHEUS:MEMORY:END -->'
SESS = '<!-- SESSIONS:START -->\ntopics\n<!-- SESSIONS:END -->'
# CRLF prose around blocks a tool wrote with LF, and one with CRLF
FILE = '# mine\r\n\r\n' + AUTO + '\n' + MEM + '\r\nbetween @docs/a.md\r\n' + SESS + '\nlast\r\n'


@pytest.fixture
def api(archeus_home, tmp_path, monkeypatch):
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'cfg'))
    tc = TempCore(archeus_home).start()

    class Api:
        root = tmp_path / 'repo'
        file = root / 'CLAUDE.md'
        core = tc
        n = 0

        def call(self, method, path, body=None, token=None):
            r = request(tc.base_url, method, path, body=body,
                        token=tc.token if token is None else token)
            return r.status, r.json()

        def post(self, path, **body):
            self.n += 1
            return self.call('POST', path, dict(body, idempotency_key='k%d' % self.n))

        def read(self, query=''):
            status, got = self.call('GET', self.path + query)
            assert status == 200, got
            return got

        def save(self, text, base=None):
            return self.post(self.path, base_hash=base or self.read()['hash'], text=text)

    a = Api()
    subprocess.run(['git', 'init', '-q', str(a.root)], check=True)
    status, p = a.post('/v1/projects', name='repo', root_paths=[str(a.root)])
    assert status == 200, p
    a.path = '/v1/projects/%s/claude-md' % p['project']['id']
    yield a
    tc.stop(kill=True)


def test_the_parts_add_up_to_the_whole_file_and_each_has_a_cost(api):
    api.file.write_bytes(FILE.encode())
    got = api.read()
    assert ''.join(x['text'] for x in got['parts']) == got['text']
    assert [x['block'] for x in got['parts']] == [
        None, 'AUTOGEN', 'ARCHEUS:MEMORY', None, 'SESSIONS', None]
    assert all(x['tokens'] == max(1, len(x['text']) // 4) for x in got['parts'])
    assert got['imports'] == ['docs/a.md']


def test_blank_space_between_blocks_is_no_part_of_its_own(api):
    text = '\n' + AUTO + '\n\n' + SESS + '\n\n'
    api.file.write_text(text, encoding='utf-8', newline='\n')
    got = api.read()
    assert [x['block'] for x in got['parts']] == ['AUTOGEN', 'SESSIONS']
    assert ''.join(x['text'] for x in got['parts']) == text


def test_a_save_keeps_every_machine_block_byte_for_byte(api):
    api.file.write_bytes(FILE.encode())
    text = api.read()['text']
    status, done = api.save(text.replace('# mine', '# rewritten').replace('last\n', 'the end\n'))
    assert status == 200 and done['changed'], done
    want = FILE.replace('# mine', '# rewritten').replace('last\r\n', 'the end\r\n')
    assert api.file.read_bytes() == want.encode()
    status, said = api.save(api.read()['text'].replace('tree', 'mine now'))
    assert status == 409 and said['detail']['blocks'] is True, said
    assert api.file.read_bytes() == want.encode()
    assert sorted(p.name for p in api.root.iterdir()) == ['.git', 'CLAUDE.md']    # history is not in the project
    assert api.read()['versions']


def test_a_stale_version_is_refused_and_nothing_is_written(api):
    api.file.write_bytes(b'one\n')
    base = api.read()['hash']
    api.file.write_bytes(b'another session wrote this\n')
    status, said = api.save('mine\n', base)
    assert status == 409 and said['detail']['changed'] is True, said
    assert api.file.read_bytes() == b'another session wrote this\n'
    assert api.read()['versions'] == []


def test_a_link_out_of_the_project_is_refused_for_read_and_for_save(api, tmp_path, monkeypatch):
    outside = tmp_path / 'outside.md'
    outside.write_bytes(CANARY.encode())
    real = os.path.realpath
    monkeypatch.setattr(os.path, 'realpath', lambda p, **kw: (
        str(outside) if str(p) == str(api.file) else real(p, **kw)))
    status, said = api.call('GET', api.path)
    assert status == 409 and 'project folder' in said['detail']['why'], said
    assert CANARY not in json.dumps(said)
    status, said = api.post(api.path, base_hash=hashlib.sha256(CANARY.encode()).hexdigest(),
                            text='x')
    assert status == 409, said
    assert outside.read_bytes() == CANARY.encode() and not api.file.exists()


def test_a_file_that_is_not_plain_text_is_left_alone(api):
    api.file.write_bytes(b'a\x00' + CANARY.encode())
    status, said = api.call('GET', api.path)
    assert status == 409 and CANARY not in json.dumps(said), said
    api.file.write_bytes(b'plain\n')
    status, said = api.save('a\x00b')
    assert status == 400 and api.file.read_bytes() == b'plain\n', said


def test_a_device_without_admin_is_refused(api):
    api.file.write_bytes(CANARY.encode())
    status, code = api.call('POST', '/v1/devices/launch/code', {})
    assert status in (200, 201), code
    reader = request(api.core.base_url, 'POST', '/v1/devices/launch/redeem',
                     body={'code': code['code'], 'platform': 'web'}).json()['token']
    for method, path, body in (
            ('GET', api.path, None),
            ('POST', api.path, {'base_hash': 'none', 'text': 'x', 'idempotency_key': 'r1'}),
            ('POST', api.path + '/restore',
             {'base_hash': 'none', 'version': 'v', 'idempotency_key': 'r2'})):
        status, said = api.call(method, path, body, token=reader)
        assert status == 403 and CANARY not in json.dumps(said), (method, path, said)
    assert api.file.read_bytes() == CANARY.encode()


def test_an_unknown_project_is_a_plain_not_found_and_a_path_is_not_taken(api):
    status, said = api.call('GET', '/v1/projects/%s/claude-md' % ids.new_id('project'))
    assert status == 404 and said['error'] == 'not_found', said
    status, said = api.call('POST', api.path, {'base_hash': 'none', 'text': 'x',
                                              'idempotency_key': 'p', 'path': 'elsewhere.md'})
    assert status == 400, said


def test_no_file_yet_then_created(api):
    got = api.read()
    assert (got['exists'], got['hash'], got['text'], got['parts']) == (False, 'none', '', [])
    status, done = api.save('# hello\n', 'none')
    assert status == 200 and done['changed'], done
    assert api.file.read_bytes() == b'# hello\n'
    events = api.call('GET', '/v1/events?limit=1000')[1]['events']
    mine = [e for e in events if e['type'] == 'project.instructions_saved']
    assert [sorted(e['payload']) for e in mine] == [['hash', 'restored', 'size']]


def test_restore_brings_the_earlier_text_back_and_keeps_todays_blocks(api):
    api.file.write_bytes(('old prose\r\n' + MEM + '\r\n').encode())
    assert api.save(api.read()['text'].replace('old', 'new'))[0] == 200
    api.file.write_bytes(('new prose\r\n' + MEM.replace('recalled', 'fresher') + '\r\n').encode())
    status, done = api.post(api.path + '/restore', base_hash=api.read()['hash'],
                            version=api.read()['versions'][0]['id'])
    assert status == 200, done
    assert api.file.read_bytes() == (
        'old prose\r\n' + MEM.replace('recalled', 'fresher') + '\r\n').encode()


@pytest.mark.parametrize('owner', ['project', 'account'])
def test_a_block_never_closed_neither_locks_nor_loses_the_text_after_it(api, tmp_path, owner):
    if owner == 'account':
        home = tmp_path / 'login'
        home.mkdir()
        status, a = api.post('/v1/accounts', harness_id='claude_code', label='l',
                             auth_kind='subscription_oauth', home_ref=str(home))
        assert status == 200, a
        api.path, api.file = '/v1/accounts/%s/claude-md' % a['id'], home / 'CLAUDE.md'
    marker = '<!-- AUTOGEN:START -->'
    api.file.write_bytes(('mine\n' + marker + '\nafter\n' + SESS + '\n').encode())
    status, done = api.save(api.read()['text'].replace('after', 'still mine'))
    assert status == 200, done
    assert api.file.read_bytes() == ('mine\n' + marker + '\nstill mine\n' + SESS + '\n').encode()
    status, done = api.post(api.path + '/restore', base_hash=done['hash'],
                            version=api.read()['versions'][0]['id'])
    assert status == 200, done
    assert api.file.read_bytes() == ('mine\n' + marker + '\nafter\n' + SESS + '\n').encode()
    # the marker itself stays, and the block after it stays a block
    assert api.save(api.read()['text'].replace(marker, ''))[0] == 409
    assert api.save(api.read()['text'].replace('topics', 'mine'))[0] == 409


# ── review round 1 ──

START, END = config._MEMORY_START, config._MEMORY_END
#: each: the text of a file, and a line that only the tools' parser counts as inside the block
DISAGREE = {
    'fenced-start': ('mine\n%s\nfact one\n```\n%s\n```\nfact two\n%s\n' % (START, START, END),
                     'fact one'),
    'fenced-end': ('mine\n%s\nfact one\n```\n%s\n```\nfact two\n%s\n' % (START, END, END),
                   'fact two'),
    'no-break-space': ('mine\n%s\xa0\nfact one\n%s\n' % (START, END), 'fact one'),
    'form-feed': ('mine\n%s\nfact one\n%s\x0c\n' % (START, END), 'fact one'),
}


def _as_account(api, tmp_path):
    home = tmp_path / 'login'
    home.mkdir()
    status, a = api.post('/v1/accounts', harness_id='claude_code', label='l',
                         auth_kind='subscription_oauth', home_ref=str(home))
    assert status == 200, a
    api.path, api.file = '/v1/accounts/%s/claude-md' % a['id'], home / 'CLAUDE.md'


@pytest.mark.parametrize('owner', ['project', 'account'])
@pytest.mark.parametrize('case', sorted(DISAGREE))
def test_what_the_tools_count_as_their_block_is_not_changed_by_a_save(api, tmp_path, owner, case):
    if owner == 'account':
        _as_account(api, tmp_path)
    text, inside = DISAGREE[case]
    api.file.write_bytes(text.encode())
    got = api.read()
    assert inside in ''.join(p['text'] for p in got['parts'] if p['block'])
    status, said = api.save(got['text'].replace(inside, 'rewritten'))
    assert status == 409 and said['detail']['blocks'] is True, said
    assert api.file.read_bytes() == text.encode()
    status, done = api.save(got['text'].replace('mine', 'still mine'))
    assert status == 200, done
    assert api.file.read_bytes() == text.replace('mine', 'still mine').encode()


@pytest.mark.parametrize('lone', [START, END], ids=['lone-start', 'lone-end'])
@pytest.mark.parametrize('lone_first', [True, False], ids=['version-lone', 'version-whole'])
def test_restore_refuses_a_version_whose_block_has_another_shape(api, lone, lone_first):
    one = 'a\n%s\n' % lone
    whole = 'a\n%s\nbody\n%s\n' % (START, END)
    first, now = (one, whole) if lone_first else (whole, one)
    api.file.write_bytes(first.encode())
    assert api.save(first.replace('a', 'b'))[0] == 200
    api.file.write_bytes(now.encode())
    status, said = api.post(api.path + '/restore', base_hash=api.read()['hash'],
                            version=api.read()['versions'][0]['id'])
    assert status == 409 and said['detail']['blocks'] is True, said
    assert api.file.read_bytes() == now.encode()


def test_restore_leaves_todays_block_byte_for_byte_when_the_endings_differ(api):
    block = '%s\nbody\n%s' % (START, END)
    api.file.write_bytes(('old\n' + block).encode())              # no newline at the end
    assert api.save('new\n' + block)[0] == 200
    today = block.replace('\n', '\r\n') + '\r\n'
    api.file.write_bytes(('new\r\n' + today).encode())
    status, done = api.post(api.path + '/restore', base_hash=api.read()['hash'],
                            version=api.read()['versions'][0]['id'])
    assert status == 200, done
    assert api.file.read_bytes() == ('old\n' + today).encode()


def test_a_changed_line_keeps_its_own_ending_and_a_new_one_its_neighbours(api):
    block = '%s\n%s%s\n' % (START, 'row\n' * 9, END)     # the tool's LF lines are the majority
    api.file.write_bytes(('one\r\ntwo\r\n' + block + 'three\r\n').encode())
    text = api.read()['text'].replace('one', 'first').replace('three\n', 'third\nfourth\n')
    assert api.save(text)[0] == 200
    assert api.file.read_bytes() == (
        'first\r\ntwo\r\n' + block + 'third\r\nfourth\r\n').encode()


def test_a_tie_between_endings_does_not_depend_on_the_hash_seed():
    code = ('from archeus.core.application.instructions import _with_endings;'
            'print(repr(_with_endings("a\\nb\\nc\\n", "a\\r\\nb\\n")))')
    said = {subprocess.run([sys.executable, '-c', code], check=True, capture_output=True,
                           text=True, env=dict(os.environ, PYTHONHASHSEED=str(seed))).stdout
            for seed in range(8)}
    assert said == {repr('a\r\nb\nc\n') + '\n'}


def test_many_identical_lines_are_saved_quickly():
    old = 'x\r\n' + 'x\n' * 8000
    new = 'y\n' + old.replace('\r\n', '\n')[2:] + 'y\n'
    started = time.perf_counter()
    out = instructions._with_endings(new, old)
    assert time.perf_counter() - started < 3
    assert out == 'y\r\n' + 'x\n' * 8000 + 'y\n'


def test_the_next_write_removes_the_temporary_file_a_killed_save_left(api):
    api.file.write_bytes(b'a\n')
    long_ago = time.time() - 3600
    stale, fresh, theirs = (api.root / n for n in (
        '.claude-md-1.tmp', '.claude-md-2.tmp', '.claude-md-mine.tmp'))
    folder = api.root / '.claude-md-3.tmp'
    for f in (stale, fresh, theirs):
        f.write_bytes(b'left\n')
    folder.mkdir()
    for f in (stale, theirs, folder):
        os.utime(f, (long_ago, long_ago))
    assert api.save('b\n')[0] == 200
    assert not stale.exists() and fresh.exists() and theirs.exists() and folder.exists()


@pytest.mark.parametrize('links', [True, False], ids=['hard-links', 'no-hard-links'])
def test_creating_a_file_somebody_else_just_created_is_a_conflict(api, monkeypatch, links):
    target = os.path.normcase(os.path.realpath(api.file))
    theirs = []
    for name in ('replace', 'rename', 'link'):
        def late(src, dst, _real=getattr(os, name), _name=name, **kw):
            if os.path.normcase(str(dst)) == target:
                if theirs == ['now']:
                    api.file.write_bytes(b'theirs\n')
                    theirs[:] = ['written']
                if not links and _name != 'replace':
                    raise OSError(1, 'no hard links here')
            return _real(src, dst, **kw)
        monkeypatch.setattr(os, name, late)
    theirs.append('now')
    status, said = api.save('mine\n', 'none')
    assert status == 409 and said['detail']['changed'] is True, said
    assert api.file.read_bytes() == b'theirs\n'
    api.file.unlink()
    status, done = api.save('mine\n', 'none')
    assert status == 200 and api.file.read_bytes() == b'mine\n', done
    assert sorted(p.name for p in api.root.iterdir()) == ['.git', 'CLAUDE.md']


PAIRS = claude_md._ALL_BLOCKS + ((config._CONV_START, config._CONV_END),)


def _tools_see(data):
    text = data.decode('utf-8')
    spans = (claude_md.block_span(text, start, end) for start, end in PAIRS)
    return [None if span is None else text[span[0]:span[1]] for span in spans]


def test_random_saves_and_restores_never_change_what_a_tool_finds(
        archeus_home, tmp_path, monkeypatch):
    path = tmp_path / 'CLAUDE.md'
    monkeypatch.setattr(instructions, '_target', lambda conn, owner: str(path))
    monkeypatch.setattr(instructions, 'new_event', lambda *a, **kw: None)
    tx = types.SimpleNamespace(conn=None, append=lambda event: None)
    who = {'actor': types.SimpleNamespace(kind='user_device')}
    marks = [m for pair in (PAIRS[0], PAIRS[3], PAIRS[-1]) for m in pair]
    pool = marks * 3 + [marks[0] + '\xa0', marks[1] + '\x0c', '  ' + marks[0], '```', '~~~',
                        claude_md._NOTE_HEAD + 'x -->', '', 'a', 'b', 'word', '@x.md']
    rng = random.Random(1773)
    saved = restored = 0
    for round_ in range(600):
        lines = [rng.choice(pool) for _ in range(rng.randint(1, 14))]
        before = ''.join(x + rng.choice(['\n', '\r\n']) for x in lines).encode()
        path.write_bytes(before)
        who['account_id'] = 'fuzz%d' % round_
        same = instructions._lf(before.decode())
        done = instructions.save(tx, base_hash=instructions._sha(before), text=same, **who)
        assert not done['changed'] and path.read_bytes() == before, before
        new = same.split('\n')
        for _ in range(rng.randint(1, 3)):
            i = rng.randrange(len(new))
            what = rng.choice(['change', 'add', 'drop'])
            if what == 'add':
                new.insert(i, rng.choice(pool + ['typed'] * 8))
            elif new[i] not in marks:
                if what == 'change':
                    new[i] = 'typed %d' % i
                elif len(new) > 1:
                    del new[i]
        try:
            done = instructions.save(tx, base_hash=instructions._sha(before),
                                     text='\n'.join(new), **who)
        except errors.Conflict:
            assert path.read_bytes() == before, before
            continue
        after = path.read_bytes()
        assert _tools_see(after) == _tools_see(before), (before, after)
        if not done['changed']:
            continue
        saved += 1
        version = instructions._stored(who['account_id'])[-1]
        try:
            instructions.restore(tx, base_hash=done['hash'], version=version, **who)
        except errors.Conflict:
            assert path.read_bytes() == after, after
            continue
        restored += 1
        assert _tools_see(path.read_bytes()) == _tools_see(after), (before, after)
    assert saved > 150 and restored > 100, (saved, restored)    # not by refusing everything
