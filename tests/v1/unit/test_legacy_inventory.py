"""`archeus migrate inventory | report` (P22-H step H1): the list of what the old
Archeus holds, read without touching it. Made-up homes only."""

import json
import os
import shutil
import subprocess
import sys

import pytest

from archeus.cli import main as cli
from archeus.infra import folders
from archeus.infra.artifacts import store
from archeus.legacy import inventory
from v1.legacy_home import FAKE_KEY, HOME_FILES, PROJECT_FILES, LegacyHome, write

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
WINDOWS = os.name == 'nt'


@pytest.fixture
def legacy():
    return LegacyHome()


def run(legacy, *extra, projects=None):
    args = ['migrate', 'inventory', '--home', legacy.home]
    for p in legacy.projects if projects is None else projects:
        args += ['--project', p]
    return cli.main(args + list(extra))


def manifest(legacy, **kw):
    return json.loads(inventory.build(legacy.home, legacy.projects, **kw))


def by_path(m):
    roots = {r['id']: r for r in m['roots']}
    return {(roots[e['root']]['kind'], e['root'], e['path']): e for e in m['entries']}


def one(m, suffix):
    found = [e for e in m['entries'] if e['path'].endswith(suffix)]
    assert len(found) == 1, (suffix, found)
    return found[0]


def test_every_store_of_the_survey_is_listed_with_its_category_size_and_hash(legacy):
    got = {}
    m = manifest(legacy)
    ids = {'project1': legacy.projects[0], 'project2': legacy.projects[1],
           'claude1': os.path.join(legacy.home, '.claude'),
           'claude2': os.path.join(legacy.home, 'work-account'),
           'codex1': os.path.join(legacy.home, '.codex'),
           'pi1': os.path.join(legacy.home, '.pi', 'agent'), 'home': legacy.home}
    assert sorted(r['id'] for r in m['roots']) == sorted(ids)
    for e in m['entries']:
        got[os.path.normpath(os.path.join(ids[e['root']], e['path']))] = e
    want = {os.path.normpath(os.path.join(legacy.home, n)): v for n, v in HOME_FILES.items()}
    for p in legacy.projects:
        want.update({os.path.normpath(os.path.join(p, n)): v for n, v in PROJECT_FILES.items()})
    assert {k: (e['category'], e['store']) for k, e in got.items()} == want
    before = legacy.before
    for path, e in got.items():
        size, _mtime, sha = before[path]
        opened = e['category'] in ('A', 'B', 'D') and e['store'] != 'harness-state'
        assert e['status'] == 'ok', path
        assert e.get('size') == (None if e['category'] == 'C' else size), path
        assert ('mtime_ns' in e) == (e['category'] != 'C'), path
        assert e.get('sha256') == (sha if opened else None), path
    assert m['notes'] == []


def test_the_login_files_and_unknown_files_are_never_opened(legacy, monkeypatch):
    opened = []
    real = inventory._open_read
    monkeypatch.setattr(inventory, '_open_read', lambda p: opened.append(p) or real(p))
    watching = [True]
    sys.addaudithook(lambda event, args: watching[0] and event == 'open'
                     and isinstance(args[0], str) and opened.append(args[0]))
    try:
        assert run(legacy) == 0
    finally:
        watching[0] = False
    assert any(p.endswith('graph.json') for p in opened)     # the watch does see reads
    names = {os.path.basename(p) for p in opened}
    assert not names & {'.credentials.json', 'auth.json', 'work.json', '.claude.json',
                        'something-new.bin', 'history.jsonl'}
    assert not [p for p in opened if p.endswith(os.path.join('agent', 'models.json'))]


def test_the_tree_is_unchanged_and_the_same_tree_gives_the_same_manifest(legacy, capsys):
    assert run(legacy) == 0
    first = capsys.readouterr().out
    assert run(legacy, projects=legacy.projects[::-1]) == 0
    assert capsys.readouterr().out == first
    assert legacy.unchanged()
    sha = first.split()[1]
    assert store.get(sha) == inventory.build(legacy.home, legacy.projects)
    assert cli.main(['migrate', 'report', sha]) == 0
    out = capsys.readouterr().out
    assert 'memory-graph' in out and '.credentials.json' in out


def test_no_secret_and_no_home_path_is_in_the_manifest_or_the_output(legacy, capsys, monkeypatch):
    assert run(legacy) == 0
    out = capsys.readouterr().out
    assert cli.main(['migrate', 'report', out.split()[1]]) == 0
    text = store.get(out.split()[1]).decode() + out + capsys.readouterr().out
    assert FAKE_KEY not in text
    for spelled in (legacy.home, legacy.home.replace('\\', '/'), legacy.home.replace('\\', '\\\\')):
        assert spelled not in text
    assert 'its home/.claude' in text


@pytest.mark.parametrize('args', (['migrate'], ['migrate', 'inventory'],
                                  ['migrate', 'inventory', '--project', 'x'],
                                  ['migrate', 'report'],
                                  ['migrate', 'inventory', '--home', 'x', '--home', 'y']))
def test_without_exactly_one_home_it_is_a_usage_error(args, capsys, archeus_home):
    assert cli.main(args) == 2
    assert 'archeus migrate inventory --home' in capsys.readouterr().err
    assert not archeus_home.exists()


def test_report_of_something_that_is_no_inventory_is_refused(capsys):
    other = store.put(b'{"kind": "other"}')
    for sha in ('0' * 64, 'nonsense', other):
        assert cli.main(['migrate', 'report', sha]) == 2
    assert 'no inventory' in capsys.readouterr().err


def refused(capsys, home, projects, word):
    args = ['migrate', 'inventory', '--home', home]
    for p in projects:
        args += ['--project', p]
    assert cli.main(args) == 2
    assert word in capsys.readouterr().err


@pytest.mark.parametrize('path', ('\\\\server\\share\\home', '//server/share/home',
                                  '\\\\?\\UNC\\server\\share', '\\\\.\\C:\\home'))
def test_a_network_or_device_path_is_refused_before_it_is_touched(path, legacy, capsys,
                                                                  monkeypatch):
    real = os.lstat
    monkeypatch.setattr(os, 'lstat', lambda p, *a, **k: pytest.fail('touched %s' % p)
                        if 'server' in str(p) else real(p, *a, **k))
    refused(capsys, path, [], 'network')
    refused(capsys, legacy.home, [path], 'network')


def test_a_mapped_network_drive_is_refused(legacy, capsys, monkeypatch):
    monkeypatch.setattr(inventory, '_remote_drive', lambda p: True)
    refused(capsys, legacy.home, [], 'network')


@pytest.mark.parametrize('what', ('home', 'project'))
def test_a_source_behind_a_link_to_a_network_is_refused(what, legacy, capsys, monkeypatch):
    alias = os.path.join(legacy.root, 'alias')
    source = legacy.home if what == 'home' else legacy.projects[0]
    link(os.path.dirname(source), alias)
    at = os.path.join(alias, os.path.basename(source))
    # the link leads to a local folder; only what is read off it says a share
    monkeypatch.setattr(folders, '_target', lambda p: '\\\\made-up\\share' if p == alias
                        else os.readlink(p))
    refused(capsys, *((at, []) if what == 'home' else (legacy.home, [at])), 'network')


@pytest.mark.parametrize('inside', (('home', '.claude'), ('alpha',)))
def test_archeus_home_inside_a_source_is_refused(inside, legacy, capsys, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', os.path.join(legacy.root, *inside, 'v1'))
    refused(capsys, legacy.home, legacy.projects, 'inside')
    assert legacy.unchanged()


def test_a_source_inside_archeus_home_is_refused(legacy, capsys, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', legacy.root)
    refused(capsys, legacy.home, [], 'inside')
    assert legacy.unchanged()


def test_archeus_home_under_the_home_but_outside_every_source_is_fine(legacy, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', os.path.join(legacy.home, 'AppData', 'Archeus'))
    assert run(legacy) == 0


def link(target, at):
    if WINDOWS:
        import _winapi
        _winapi.CreateJunction(target, at)
    else:
        os.symlink(target, at, target_is_directory=True)


def test_a_link_inside_a_root_is_recorded_and_not_followed(legacy):
    outside = os.path.join(legacy.root, 'elsewhere')
    write(os.path.join(outside, 'secret.md'), b'outside')
    link(outside, os.path.join(legacy.projects[0], 'notes', 'out'))
    m = manifest(legacy)
    e = one(m, 'notes/out')
    assert (e['status'], e.get('sha256')) == ('link', None)
    assert not [e for e in m['entries'] if e['path'].endswith('secret.md')]


@pytest.mark.parametrize('what', ('home', 'project', 'claude', 'account', 'above-account'))
def test_a_source_that_is_a_link_is_refused(what, legacy, capsys):
    at = os.path.join(legacy.root, 'linked')
    if what == 'home':
        link(legacy.home, at)
        refused(capsys, at, [], 'link')
    elif what == 'project':
        link(legacy.projects[0], at)
        refused(capsys, legacy.home, [at], 'link')
    elif what == 'claude':
        other = os.path.join(legacy.root, 'other-home')
        os.makedirs(other)
        link(os.path.join(legacy.home, '.claude'), os.path.join(other, '.claude'))
        refused(capsys, other, [], 'link')
    else:
        at = os.path.join(legacy.home, 'linked')
        link(legacy.root if what == 'above-account' else os.path.join(legacy.home, 'work-account'), at)
        d = os.path.join(at, 'alpha') if what == 'above-account' else at
        legacy.settings({'accounts': [{'name': 'x', 'dir': d}]})
        refused(capsys, legacy.home, [], 'link')


def test_accounts_outside_the_home_are_not_read_and_a_tilde_means_the_home_given(legacy):
    outside = os.path.join(legacy.root, 'real-looking')
    write(os.path.join(outside, 'CLAUDE.md'), b'x')
    legacy.settings({'accounts': [{'name': 'o', 'dir': outside}, {'name': 'v', 'dir': '$HOME/x'},
                                  {'name': 'work', 'dir': '~/work-account'}]})
    m = manifest(legacy)
    assert [r['path'] for r in m['roots'] if r['id'] == 'claude2'] == ['its home/work-account']
    assert not [r for r in m['roots'] if r['id'] == 'claude3']
    assert len(m['notes']) == 2


def test_unreadable_settings_are_said(legacy):
    write(os.path.join(legacy.home, '.claude', 'archeus.json'), b'{not json')
    assert manifest(legacy)['notes'] == ['.claude/archeus.json could not be parsed: accounts '
                                         'named only there are not listed']


def test_a_path_longer_than_260_characters_is_listed(legacy):
    deep = os.path.join(legacy.projects[0], 'docs', *['d' * 60] * 5)
    name = os.path.join(deep, 'far.md')
    long = '\\\\?\\' + name if WINDOWS else name
    os.makedirs(os.path.dirname(long))
    with open(long, 'wb') as f:
        f.write(b'far')
    try:
        assert len(name) > 260
        e = one(manifest(legacy), 'far.md')
        assert (e['status'], e['size'], len(e['sha256'])) == ('ok', 3, 64)
    finally:
        shutil.rmtree(('\\\\?\\' if WINDOWS else '') + os.path.join(legacy.projects[0], 'docs'))


def test_a_project_that_cannot_be_listed_is_refused(legacy, monkeypatch, capsys):
    real = os.listdir

    def denied(path):
        if str(path).endswith('alpha'):
            raise PermissionError(path)
        return real(path)
    monkeypatch.setattr(os, 'listdir', denied)
    refused(capsys, legacy.home, legacy.projects, 'could not be read')


def test_a_file_that_vanishes_during_the_run_is_said_and_not_fatal(legacy, monkeypatch, capsys):
    real = inventory._open_read

    def vanishing(path):
        if path.endswith('hits.log'):
            raise FileNotFoundError(path)
        return real(path)
    monkeypatch.setattr(inventory, '_open_read', vanishing)
    assert run(legacy) == 0
    assert 'vanished' in capsys.readouterr().out


def test_a_file_that_keeps_changing_is_said_and_has_no_hash(legacy, monkeypatch):
    real = inventory._open_read
    log = os.path.join(legacy.projects[0], '.archeus', 'bash-log.txt')

    def growing(path):
        if path.endswith('bash-log.txt') and 'alpha' in path:
            with open(log, 'ab') as f:
                f.write(b'x')
        return real(path)
    monkeypatch.setattr(inventory, '_open_read', growing)
    hit = [e for e in manifest(legacy)['entries'] if e['status'] != 'ok']
    assert [(e['root'], e['status'], e.get('sha256')) for e in hit] == [
        ('project1', 'changed', None)]


def test_a_file_being_read_can_still_be_renamed(legacy):
    path = os.path.join(legacy.projects[0], '.archeus', 'bash-log.txt')
    with inventory._open_read(path):
        os.rename(path, path + '.1')


def test_the_command_imports_no_old_loader(legacy, tmp_path):
    decoy = tmp_path / 'decoy'
    write(str(decoy / '.claude' / 'archeus.json'), b'{not json')
    env = dict(os.environ, HOME=str(decoy), USERPROFILE=str(decoy),
               CLAUDE_CONFIG_DIR=str(decoy / '.claude'))
    code = ('import sys\n'
            'from claude_sessions.cli import dispatch\n'
            'try:\n'
            '    dispatch(["archeus", "migrate", "inventory", "--home", sys.argv[1]])\n'
            'except SystemExit as e:\n'
            '    assert e.code == 0, e.code\n'
            'bad = [m for m in sys.modules if m.split(".")[0] == "claude_sessions"\n'
            '       and m not in ("claude_sessions", "claude_sessions.cli")]\n'
            'assert not bad, bad\n')
    r = subprocess.run([sys.executable, '-c', code, legacy.home], cwd=ROOT, env=env,
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    assert os.listdir(str(decoy / '.claude')) == ['archeus.json']
