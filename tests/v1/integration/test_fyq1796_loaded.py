"""fyq1796: which CLAUDE.md files a session in a project loads, and what may be looked at."""
import builtins
import json
import os
import subprocess
import types

import pytest

from archeus.api import routes
from archeus.core.application import instructions
from archeus.harnesses import sources
from archeus.infra import folders
from v1.judge.http import TempCore, request

SENTINEL = 'PELICAN-4410'


def junction(link, target):
    """A folder that stands for another, as anyone can make one."""
    if os.name == 'nt':
        subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(target)], check=True,
                       capture_output=True)
    else:
        os.symlink(target, link, target_is_directory=True)


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8', newline='\n')


@pytest.fixture
def api(archeus_home, tmp_path, monkeypatch):
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'cfg'))
    monkeypatch.setenv('HOME', str(tmp_path / 'me'))
    monkeypatch.setenv('USERPROFILE', str(tmp_path / 'me'))
    # the folders above tmp_path are the real person's: no test looks into them
    real, top = sources._claude_mds, os.path.join(os.path.normcase(str(tmp_path)), '')
    monkeypatch.setattr(sources, '_claude_mds', lambda wd: [
        m for m in real(wd) if os.path.normcase(m[2]).startswith(top)])
    tc = TempCore(archeus_home).start()

    class Api:
        base = tmp_path / 'work'
        root = base / 'repo'
        login = tmp_path / 'me' / 'login'
        core = tc
        n = 0

        def call(self, method, path, body=None, token=None):
            r = request(tc.base_url, method, path, body=body,
                        token=tc.token if token is None else token)
            return r.status, r.json()

        def post(self, path, **body):
            self.n += 1
            status, got = self.call('POST', path, dict(body, idempotency_key='k%d' % self.n))
            assert status == 200, got
            return got

        def account(self, label, home):
            home.mkdir(parents=True, exist_ok=True)
            return self.post('/v1/accounts', harness_id='claude_code', label=label,
                             auth_kind='subscription_oauth', home_ref=str(home))

        def read(self, query=''):
            status, got = self.call('GET', self.path + query)
            assert status == 200, got
            return got

        def by_path(self, got=None):
            """{kind and the last two parts of the path: entry}."""
            return {(f['kind'], '/'.join(f['path'].replace('\\', '/').split('/')[-2:])): f
                    for f in (got or self.read())['files']}

    a = Api()
    subprocess.run(['git', 'init', '-q', str(a.root)], check=True)
    a.path = '/v1/projects/%s/claude-md/loaded' % a.post(
        '/v1/projects', name='repo', root_paths=[str(a.root)])['project']['id']
    yield a
    tc.stop(kill=True)


@pytest.fixture
def looked(monkeypatch):
    """Every path `instructions` asked the disk about."""
    seen = []

    def lstat(path, *a, **kw):
        seen.append(os.path.normcase(str(path)))
        return os.lstat(path, *a, **kw)

    def opened(path, *a, **kw):
        seen.append(os.path.normcase(str(path)))
        return builtins.open(path, *a, **kw)

    spy = types.SimpleNamespace(**{n: getattr(os, n) for n in dir(os) if not n.startswith('__')})
    spy.lstat = lstat
    monkeypatch.setattr(instructions, 'os', spy)
    monkeypatch.setattr(instructions, 'open', opened, raising=False)
    return lambda under: [p for p in seen if p.startswith(os.path.normcase(str(under)))]


def imports(entry):
    return {i['name']: i['exists'] for i in entry['imports']}


def test_the_files_broad_to_narrow_with_size_tokens_and_imports_and_no_text(api):
    api.account('mine', api.login)
    write(api.login / 'CLAUDE.md', SENTINEL + ' account\n')
    write(api.base / 'CLAUDE.md', SENTINEL + ' parent\n@repo/docs/a.md\n')
    write(api.root / 'docs' / 'a.md', 'a')
    write(api.root / 'CLAUDE.md', SENTINEL + '\n@docs/a.md and @docs/gone.md\n'
          '@~/login/extra.md `@docs/in-code.md`\n@docs\n')
    write(api.login / 'extra.md', 'x')
    write(api.root / 'CLAUDE.local.md', 'local ' * 20)

    got = api.read()
    assert SENTINEL not in json.dumps(got)
    # the account's, tmp_path's three places, the three of `work`, then the project's
    assert [f['kind'] for f in got['files']] == (
        ['account'] + ['parent'] * 6 + ['project', 'project', 'local'])
    assert '/work/' in got['files'][4]['path'].replace('\\', '/')     # nearest parent last
    files = api.by_path(got)
    parent = files['parent', 'work/CLAUDE.md']
    assert parent['exists'] and parent['account'] is None and not parent['editable']
    assert imports(parent) == {'repo/docs/a.md': True}
    mine = files['project', 'repo/CLAUDE.md']
    assert mine['editable'] and mine['size'] == (api.root / 'CLAUDE.md').stat().st_size
    assert mine['tokens'] == len((api.root / 'CLAUDE.md').read_text(encoding='utf-8')) // 4
    # a folder is no file to import, and what stands in code is no import
    assert imports(mine) == {'docs/a.md': True, 'docs/gone.md': False,
                             '~/login/extra.md': True}
    local = files['local', 'repo/CLAUDE.local.md']
    assert local['exists'] and local['tokens'] == 30 and not local['editable']
    other = files['project', '.claude/CLAUDE.md']
    assert other['exists'] is False and other['unread'] is None and other['tokens'] is None
    account = got['files'][0]
    assert (account['kind'], account['account'], account['exists']) == ('account', 'mine', True)
    assert got['tokens'] == sum(f['tokens'] or 0 for f in got['files'])
    assert not got['per_account'] and not got['cut'] and got['more_files'] == 0
    assert got['limits'] == {'files': 100, 'imports': 30, 'seconds': 2.0}


def test_an_import_outside_the_project_and_the_login_folder_is_not_looked_at(
        api, tmp_path, looked):
    api.account('mine', api.login)
    write(tmp_path / 'private' / 'key.md', 'k')
    write(api.base / 'sibling.md', 's')
    names = ['@' + (tmp_path / 'private' / 'key.md').as_posix(), '@../sibling.md',
             '@~/../private/key.md', '@~somebody/a.md', '@C:secret.md', '@docs/a.md:stream',
             '@./nul']
    write(api.root / 'CLAUDE.md', ' '.join(names))
    write(api.base / 'CLAUDE.md', '@sibling.md')     # a parent's neighbour is outside too

    files = api.by_path()
    assert imports(files['project', 'repo/CLAUDE.md']) == {n[1:]: None for n in names}
    assert imports(files['parent', 'work/CLAUDE.md']) == {'sibling.md': None}
    assert not looked(tmp_path / 'private')
    assert not looked(api.base / 'sibling.md')


def test_a_network_path_is_never_looked_at(api, monkeypatch, looked):
    away = api.root / 'share'
    write(away / 'far.md', 'f')
    write(api.root / 'CLAUDE.md', '@share/far.md')
    real = folders._away
    monkeypatch.setattr(folders, '_away', lambda p: folders.NETWORK if os.path.normcase(
        os.path.abspath(p)).startswith(os.path.normcase(str(away))) else real(p))
    api.account('far', away / 'login')

    got = api.read()
    files = api.by_path(got)
    assert imports(files['project', 'repo/CLAUDE.md']) == {'share/far.md': None}
    theirs = got['files'][0]
    assert (theirs['unread'], theirs['exists']) == ('network', None)
    assert not looked(away)


def test_a_folder_replaced_by_a_junction_is_not_followed(api, tmp_path, looked):
    outside = tmp_path / 'outside'
    write(outside / 'CLAUDE.md', SENTINEL + ' @elsewhere.md')
    junction(api.root / '.claude', outside)
    junction(api.root / 'docs', outside)
    write(api.root / 'CLAUDE.md', '@docs/CLAUDE.md @docs/gone.md')

    got = api.read()
    files = api.by_path(got)
    linked = files['project', '.claude/CLAUDE.md']
    assert (linked['unread'], linked['exists'], linked['size'], linked['imports']) == (
        'link', None, None, [])
    assert imports(files['project', 'repo/CLAUDE.md']) == {'docs/CLAUDE.md': None,
                                                           'docs/gone.md': None}
    assert 'elsewhere' not in json.dumps(got)
    assert not looked(os.path.join(str(api.root), '.claude', ''))
    assert not looked(os.path.join(str(api.root), 'docs', ''))
    assert looked(os.path.join(str(api.root), '.claude'))      # the spy does see the walk


def test_a_file_that_is_a_link_is_not_read(api, tmp_path):
    write(tmp_path / 'outside' / 'key.md', SENTINEL)
    try:
        os.symlink(tmp_path / 'outside' / 'key.md', api.root / 'CLAUDE.md')
    except OSError:
        pytest.skip('this user may not create symlinks')
    mine = api.by_path()['project', 'repo/CLAUDE.md']
    assert (mine['unread'], mine['size'], mine['tokens']) == ('link', None, None)


def test_the_limits_are_kept_and_said(api, monkeypatch):
    api.account('mine', api.login)
    write(api.root / 'CLAUDE.md', ' '.join('@d/%d.md' % i for i in range(35)))
    write(api.root / 'CLAUDE.local.md', 'x' * (instructions.MAX_BYTES + 1))
    mine = api.by_path()['project', 'repo/CLAUDE.md']
    assert len(mine['imports']) == 30 and mine['more_imports'] == 5
    local = api.by_path()['local', 'repo/CLAUDE.local.md']
    assert (local['exists'], local['unread'], local['tokens']) == (True, 'too_large', None)
    assert local['size'] == instructions.MAX_BYTES + 1

    every = len(api.read()['files'])
    monkeypatch.setattr(instructions, 'MAX_FILES', 4)
    got = api.read()
    # the account's and the project's stay, the parent folders go
    assert [f['kind'] for f in got['files']] == ['account', 'project', 'project', 'local']
    assert got['more_files'] == every - 4 > 0 and got['limits']['files'] == 4


def test_past_the_time_limit_nothing_more_is_looked_at(api, monkeypatch, looked):
    write(api.root / 'CLAUDE.md', '@a.md @b.md')
    ticks = iter(range(0, 1000))
    fake = types.SimpleNamespace(monotonic=lambda: next(ticks) * 0.9, time=instructions.time.time,
                                 time_ns=instructions.time.time_ns)
    monkeypatch.setattr(instructions, 'time', fake)
    got = api.read()
    assert got['cut']
    # deadline at 2.0: two looks, then nothing
    assert [f['unread'] for f in got['files']].count('time') >= len(got['files']) - 2
    assert not looked(api.base / 'CLAUDE.md')


def test_each_accounts_own_file_is_listed_under_its_label(api, tmp_path):
    api.account('work', api.login)
    second = api.account('home', tmp_path / 'me' / 'other')
    write(api.login / 'CLAUDE.md', 'a' * 40)
    write(api.root / 'CLAUDE.md', 'b' * 80)
    got = api.read()
    theirs = {f['account']: f for f in got['files'] if f['kind'] == 'account'}
    assert theirs['work']['tokens'] == 10 and theirs['home']['exists'] is False
    assert got['per_account'] and got['tokens'] == 20
    one = api.read('?account=' + second['id'])
    assert [f['account'] for f in one['files'] if f['kind'] == 'account'] == ['home']


def test_it_is_read_like_the_projects_file_itself(api):
    key = ('GET', '/v1/projects/{id}/claude-md/loaded')
    route = next(r for r in routes.ROUTES if (r.method, r.path) == key)
    assert route.scope == 'admin' and key in routes.PRIVILEGED
    status, _ = api.call('GET', api.path.replace('prj_', 'prj_x'))
    assert status == 404
