"""fyq1768: an account's global CLAUDE.md through the API: never lose the person's text."""
import hashlib
import json
import logging
import os

import pytest

from archeus.core.application import errors, instructions
from archeus.core.domain import ids
from archeus.core.domain.values import Ref
from v1.judge.http import TempCore, request

CANARY = 'KINGFISHER-7731'
BOM = b'\xef\xbb\xbf'
BLOCK = '<!-- ARCHEUS:MEMORY:START -->\r\nrecalled\r\n<!-- ARCHEUS:MEMORY:END -->\r\n'


@pytest.fixture
def api(archeus_home, tmp_path, monkeypatch):
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'cfg'))
    tc = TempCore(archeus_home).start()

    class Api:
        home = tmp_path / 'login'
        file = home / 'CLAUDE.md'
        core = tc
        n = 0

        def call(self, method, path, body=None, token=None):
            r = request(tc.base_url, method, path, body=body,
                        token=tc.token if token is None else token)
            return r.status, r.json()

        def post(self, path, **body):
            self.n += 1
            return self.call('POST', path, dict(body, idempotency_key='k%d' % self.n))

        def account(self, home):
            status, a = self.post('/v1/accounts', harness_id='claude_code', label=home.name,
                                  auth_kind='subscription_oauth', home_ref=str(home))
            assert status == 200, a
            return '/v1/accounts/%s/claude-md' % a['id']

        def read(self, query=''):
            status, got = self.call('GET', self.path + query)
            assert status == 200, got
            return got

        def save(self, text, base=None):
            return self.post(self.path, base_hash=base or self.read()['hash'], text=text)

    a = Api()
    a.home.mkdir()
    a.path = a.account(a.home)
    yield a
    tc.stop(kill=True)


def test_no_file_yet_then_a_first_save(api):
    got = api.read()
    assert (got['exists'], got['hash'], got['text'], got['versions']) == (False, 'none', '', [])
    status, done = api.save('hello\n', 'none')
    assert status == 200 and done['changed'], done
    assert api.file.read_bytes() == b'hello\n' and api.read()['versions'] == []


def test_bom_and_crlf_survive_and_the_old_text_is_kept(api):
    before = BOM + b'# mine\r\nline two\r\n'
    api.file.write_bytes(before)
    got = api.read()
    assert got['text'] == '# mine\nline two\n'
    assert got['hash'] == hashlib.sha256(before).hexdigest()
    status, done = api.save(got['text'], got['hash'])
    assert status == 200 and not done['changed'] and api.read()['versions'] == []
    status, done = api.save('# mine\nline 2\nadded\n')
    assert status == 200, done
    assert api.file.read_bytes() == BOM + b'# mine\r\nline 2\r\nadded\r\n'
    kept = api.read()['versions']
    assert len(kept) == 1
    assert api.read('?version=' + kept[0]['id'])['version']['text'] == '# mine\nline two\n'
    assert [p.name for p in api.home.iterdir()] == ['CLAUDE.md']      # no temporary file left


def test_mixed_endings_keep_each_line_its_own(api):
    api.file.write_bytes(b'a\r\nb\nc\r\n')
    assert api.save('a\nb\nc\nd\n')[0] == 200
    assert api.file.read_bytes() == b'a\r\nb\nc\r\nd\r\n'


def test_restore_brings_back_the_exact_bytes_and_can_itself_be_undone(api):
    first, second = BOM + b'one\r\n', BOM + b'two\r\n'
    api.file.write_bytes(first)
    assert api.save('two\n')[0] == 200
    status, done = api.post(api.path + '/restore', base_hash=api.read()['hash'],
                            version=api.read()['versions'][0]['id'])
    assert status == 200, done
    assert api.file.read_bytes() == first
    newest = api.read()['versions'][0]['id']
    status, _ = api.post(api.path + '/restore', base_hash=done['hash'], version=newest)
    assert status == 200 and api.file.read_bytes() == second


def test_a_save_on_a_file_that_changed_meanwhile_writes_nothing(api):
    api.file.write_bytes(b'one\n')
    base = api.read()['hash']
    api.file.write_bytes(b'changed by someone else\n')
    for stale in (base, 'none'):
        status, said = api.save(CANARY, stale)
        assert status == 409 and said['detail']['changed'] is True, said
    assert api.file.read_bytes() == b'changed by someone else\n'
    assert api.read()['versions'] == []


@pytest.mark.parametrize('name', ['AUTOGEN', 'SESSIONS', 'ARCHEUS:MEMORY'])
def test_an_edit_that_touches_a_machine_block_is_refused(api, name):
    block = '<!-- %s:START -->\nrow\n<!-- %s:END -->\n' % (name, name)
    api.file.write_text('mine\n' + block, encoding='utf-8', newline='\n')
    before = api.file.read_bytes()
    for text in ('mine\n', 'mine\n' + block.replace('row', 'mine now'),
                 'mine\n' + block.replace(':END -->', ':END --> x'), 'mine\n' + block + block):
        status, said = api.save(text)
        assert status == 409 and 'machine-written block' in said['detail']['why'], said
        assert api.file.read_bytes() == before
    assert api.save('rewritten\n' + block + 'after\n')[0] == 200


def test_restore_keeps_the_machine_blocks_as_they_are_now(api):
    api.file.write_bytes(('old prose\r\n' + BLOCK).encode())
    assert api.save('new prose\n' + BLOCK.replace('\r\n', '\n'))[0] == 200
    api.file.write_bytes(('new prose\r\n' + BLOCK.replace('recalled', 'fresher')).encode())
    status, done = api.post(api.path + '/restore', base_hash=api.read()['hash'],
                            version=api.read()['versions'][0]['id'])
    assert status == 200, done
    assert api.file.read_bytes() == ('old prose\r\n' + BLOCK.replace('recalled', 'fresher')).encode()
    # a version without the block cannot be restored over a file that has one
    api.file.write_bytes(b'plain\n')
    assert api.save('plain two\n')[0] == 200
    plain = api.read()['versions'][0]['id']
    api.file.write_bytes(BLOCK.encode())
    status, said = api.post(api.path + '/restore', base_hash=api.read()['hash'], version=plain)
    assert status == 409 and api.file.read_bytes() == BLOCK.encode(), said


@pytest.mark.parametrize('content', [b'\xff\xfe' + CANARY.encode(), b'x' * (256 * 1024 + 1)],
                         ids=['not-utf-8', 'too-big'])
def test_a_file_that_cannot_be_shown_whole_is_left_alone(api, content):
    api.file.write_bytes(content)
    status, said = api.call('GET', api.path)
    assert status == 409 and CANARY not in json.dumps(said), said
    status, _ = api.save('x', hashlib.sha256(content).hexdigest())
    assert status == 409 and api.file.read_bytes() == content


def test_the_size_bound_is_in_bytes(api):
    status, said = api.save('é' * (128 * 1024 + 1), 'none')
    assert status == 400 and not api.file.exists(), said


def test_nothing_is_written_when_the_old_text_cannot_be_kept(api, archeus_home):
    api.file.write_bytes(b'precious\n')
    (archeus_home / 'backups').mkdir(exist_ok=True)
    (archeus_home / 'backups' / 'claude-md').write_text('in the way')
    status, said = api.save('new\n', hashlib.sha256(b'precious\n').hexdigest())
    assert status == 409 and api.file.read_bytes() == b'precious\n', said


def test_only_the_newest_versions_are_kept(api, monkeypatch):
    monkeypatch.setattr(instructions, 'KEEP', 3)
    for i in range(6):
        assert api.save('text %d\n' % i)[0] == 200
    kept = api.read()['versions']
    assert [api.read('?version=' + v['id'])['version']['text'] for v in kept] == [
        'text 4\n', 'text 3\n', 'text 2\n']


def test_a_version_is_named_by_its_id_only(api):
    api.file.write_bytes(b'a\n')
    for bad in ('..%2F..%2Farcheus.db', '0' * 20 + '-' + '0' * 64):
        assert api.call('GET', api.path + '?version=' + bad)[0] == 404


def test_a_link_that_leaves_the_home_is_refused(api, tmp_path, monkeypatch):
    outside = tmp_path / 'outside.md'
    outside.write_bytes(CANARY.encode())
    real = os.path.realpath
    monkeypatch.setattr(os.path, 'realpath', lambda p, **kw: (
        str(outside) if str(p) == str(api.file) else real(p, **kw)))
    status, said = api.call('GET', api.path)
    assert status == 409 and 'link' in said['detail']['why'] and CANARY not in json.dumps(said)
    assert api.post(api.path, base_hash='none', text='x')[0] == 409
    assert outside.read_bytes() == CANARY.encode() and not api.file.exists()


def test_a_link_to_the_login_file_is_refused(api, monkeypatch):
    secret = api.home / '.credentials.json'
    secret.write_bytes(CANARY.encode())
    real = os.path.realpath
    monkeypatch.setattr(os.path, 'realpath', lambda p, **kw: (
        str(secret) if str(p) == str(api.file) else real(p, **kw)))
    status, said = api.call('GET', api.path)
    assert status == 409 and CANARY not in json.dumps(said), said
    assert api.post(api.path, base_hash=hashlib.sha256(CANARY.encode()).hexdigest(),
                    text='x')[0] == 409
    assert secret.read_bytes() == CANARY.encode()


def test_a_real_link_out_of_the_home_is_refused(api, tmp_path):
    outside = tmp_path / 'outside.md'
    outside.write_bytes(b'theirs\n')
    try:
        os.symlink(outside, api.file)
    except OSError:
        pytest.skip('this account cannot make a symbolic link')
    assert api.call('GET', api.path)[0] == 409
    assert api.post(api.path, base_hash=hashlib.sha256(b'theirs\n').hexdigest(), text='x')[0] == 409
    assert outside.read_bytes() == b'theirs\n'


def test_the_path_comes_from_the_account_only(api):
    status, said = api.call('POST', api.path, {'base_hash': 'none', 'text': 'x', 'idempotency_key': 'p',
                                              'path': str(api.home / 'x.md')})
    assert status == 400, said
    assert api.call('GET', '/v1/accounts/%s/claude-md' % ids.new_id('account'))[0] == 404
    status, other = api.post('/v1/accounts', harness_id='codex', label='c',
                             auth_kind='subscription_oauth', home_ref=str(api.home / 'codex'))
    assert status == 200, other
    assert api.call('GET', '/v1/accounts/%s/claude-md' % other['id'])[0] == 409


def test_the_default_login_is_the_active_claude_folder(api, tmp_path, monkeypatch):
    from claude_sessions import config
    default = tmp_path / 'default-login'
    default.mkdir()
    (default / 'CLAUDE.md').write_bytes(b'default\n')
    monkeypatch.setattr(config, 'config_dir', str(default))
    status, a = api.post('/v1/accounts', harness_id='claude_code', label='d',
                         auth_kind='subscription_oauth')
    assert status == 200, a
    assert api.call('GET', '/v1/accounts/%s/claude-md' % a['id'])[1]['text'] == 'default\n'


def test_only_a_user_with_the_admin_scope_reads_or_writes(api):
    api.file.write_bytes(CANARY.encode())
    status, code = api.call('POST', '/v1/devices/launch/code', {})   # a read-only browser
    assert status == 200 or status == 201, code
    r = request(api.core.base_url, 'POST', '/v1/devices/launch/redeem',
                body={'code': code['code'], 'platform': 'web'})
    reader = r.json()['token']
    write = {'base_hash': 'none', 'text': 'x', 'idempotency_key': 'r1'}
    for method, path, body in (('GET', api.path, None), ('POST', api.path, write),
                               ('POST', api.path + '/restore',
                                {'base_hash': 'none', 'version': 'v', 'idempotency_key': 'r2'})):
        status, said = api.call(method, path, body, token=reader)
        assert status == 403 and CANARY not in json.dumps(said), (method, path, said)
        assert request(api.core.base_url, method, path, body=body).status == 401
    account = api.path.split('/')[3]
    for command, kw in ((instructions.save, {'text': 'x'}),
                        (instructions.restore, {'version': 'v'})):
        with pytest.raises(errors.NotPermitted):
            api.core.core.db.writer.submit(command, dict(
                kw, actor=Ref('execution', ids.new_id('execution')),
                account_id=account, base_hash='none')).result(10)
    assert api.file.read_bytes() == CANARY.encode()


def test_the_text_reaches_no_event_log_error_or_database(api, archeus_home, caplog):
    caplog.set_level(logging.DEBUG)
    text = CANARY + '\n<!-- AUTOGEN:START -->\n<!-- AUTOGEN:END -->\n'
    assert api.save('first\n')[0] == 200
    said = [api.save(text, 'none'), api.save(text),
            api.post(api.path, base_hash='none', text=CANARY * 20000),
            api.post(api.path, base_hash='none', text=CANARY * 80000),
            api.post(api.path, base_hash='none', text=[CANARY]),
            api.post(api.path, base_hash='none', text=CANARY + '\ud800')]
    assert all(status >= 400 for status, _ in said), said
    assert CANARY not in json.dumps(said)
    assert api.save(CANARY + '\n')[0] == 200 and api.save('after\n')[0] == 200
    events = api.call('GET', '/v1/events?limit=1000')[1]
    mine = [e for e in events['events'] if e['type'] == 'account.instructions_saved']
    assert [sorted(e['payload']) for e in mine] == [['hash', 'restored', 'size']] * 3
    assert CANARY not in json.dumps(events)
    assert CANARY not in caplog.text
    for name in ('archeus.db', 'archeus.db-wal'):
        p = archeus_home / name
        assert not p.exists() or CANARY.encode() not in p.read_bytes(), name


def test_a_read_only_file_leaves_no_stray_copy(api):
    api.file.write_bytes(b'locked\n')
    api.file.chmod(0o444)
    try:
        status, said = api.save('new\n')
        assert [p.name for p in api.home.iterdir()] == ['CLAUDE.md'], (status, said)
        assert status == 409 and 'read-only' in said['detail']['why'], said
        assert api.file.read_bytes() == b'locked\n'
    finally:
        api.file.chmod(0o644)
