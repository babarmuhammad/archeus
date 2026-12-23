"""fyq1773: a project's CLAUDE.md through the API, by part with its cost."""
import hashlib
import json
import os
import subprocess

import pytest

from archeus.core.domain import ids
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


@pytest.mark.skipif(os.name == 'nt', reason='Windows has no permission bits to lose')
def test_a_save_keeps_the_files_mode_whatever_the_umask_is(api):
    api.file.write_bytes(b'a\n')
    api.file.chmod(0o664)
    old = os.umask(0o077)
    try:
        assert api.save('b\n')[0] == 200
    finally:
        os.umask(old)
    assert api.file.stat().st_mode & 0o777 == 0o664
