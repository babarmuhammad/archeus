"""Inventory row 47, last piece: a worktree's committed head merged into the branch of the
repository's main worktree, from any `admin` device. Real temporary repositories only."""

import hashlib
import os
import subprocess
import sys

import pytest

from archeus.api import auth
from archeus.core.domain import ids
from archeus.core.world import merge, worktrees
from archeus.node import local
from archeus.node.local import LocalNode

from v1.integration.test_execution_http import _post
from v1.integration.test_fyq1803_add_folder import TUNNEL, _paired, core as remote  # noqa: F401
from v1.integration.test_sessions_http import core  # noqa: F401

pytestmark = pytest.mark.skipif(sys.platform != 'win32',
                                reason='Core runs git in a project repository on Windows only')


#: the real one, kept before the fixture below replaces it
PERSON_ENV = getattr(local, '_person_env', None)


@pytest.fixture(autouse=True)
def unhurried(monkeypatch, tmp_path):
    """A loaded test machine must not turn a preview into "time limit reached": the limit has
    its own test. And Core asks the person's own git for a few settings: the person here is
    *tmp_path*, never whoever runs the tests."""
    monkeypatch.setattr(merge, 'SECONDS', 120)
    env = {k: os.environ[k] for k in ('SYSTEMROOT', 'WINDIR', 'TEMP', 'TMP') if k in os.environ}
    env.update(HOME=str(tmp_path), USERPROFILE=str(tmp_path), GIT_ATTR_NOSYSTEM='1',
               GIT_CONFIG_SYSTEM=str(tmp_path / 'system.gitconfig'))
    monkeypatch.setattr(local, '_person_env', lambda: dict(env), raising=False)


class Person:
    """The person's own git: their global configuration, which Core's git never reads."""

    def __init__(self, base, config=''):
        self.config = base / '.gitconfig'
        self.config.write_text(config)

    def git(self, cwd, *args, check=True, stdin=b''):
        env = dict(os.environ, GIT_CONFIG_GLOBAL=str(self.config), GIT_CONFIG_NOSYSTEM='1')
        r = subprocess.run(['git', '-c', 'user.name=p', '-c', 'user.email=p@example.invalid',
                            '-c', 'commit.gpgsign=false', *args], cwd=str(cwd), env=env,
                           capture_output=True, input=stdin, check=check)
        return r.stdout.decode('utf-8', 'replace')

    def status(self, cwd):
        return self.git(cwd, 'status', '--porcelain')

    def head(self, cwd):
        return self.git(cwd, 'rev-parse', 'HEAD').strip()


def write(root, name, data):
    p = root / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data if isinstance(data, bytes) else data.encode('utf-8'))


def commit(person, cwd, files, message='change'):
    for name, data in files.items():
        write(cwd, name, data)
    # by name: Core writes its own ignored folder into a registered repository meanwhile
    person.git(cwd, 'add', '-f', '--', *files)
    person.git(cwd, 'commit', '-qm', message)


def make(tc, tmp_path, *, config='', files=None, theirs=None, attrs=None, name='repo'):
    """A registered repository with one worktree `side` one commit ahead."""
    tmp_path.mkdir(parents=True, exist_ok=True)
    person = Person(tmp_path, config)
    main = tmp_path / name
    main.mkdir()
    person.git(main, 'init', '-q', '-b', 'main')
    files = dict(files or {'a.txt': 'one\ntwo\n', 'b.txt': 'x\n'})
    if attrs:
        files['.gitattributes'] = attrs
    commit(person, main, files, 'base')
    for f in files:                          # checked out the way this person's git does it
        os.remove(main / f)
    person.git(main, 'checkout', '-q', '.')
    side = tmp_path / 'side'
    person.git(main, 'worktree', 'add', '-q', '-b', 'side', str(side))
    commit(person, side, theirs or {'a.txt': 'one\ntwo\nthree\n', 'new.txt': 'new\n'})
    r = _post(tc, '/v1/projects', {'name': tmp_path.name, 'root_paths': [str(main)]})
    assert r.status == 200, r.json()
    pid = r.json()['project']['id']
    rid = tc.http('GET', '/v1/projects/%s' % pid).json()['repositories'][0]['id']
    return person, main, side, rid


def tree_of(tc, rid, name='side'):
    got = tc.http('GET', '/v1/repositories/%s/worktrees' % rid).json()['trees']
    return next(t['id'] for t in got if t['name'] == name)


#: seconds a test waits for an answer: a loaded machine takes longer than the client's 15
WAIT = 180
#: 89 before the reads were asked in one session
MOST_STARTS = 45


def preview(tc, rid, tree, **kw):
    return tc.http('GET', '/v1/repositories/%s/worktrees/merge?tree=%s' % (rid, tree),
                   timeout=WAIT, **kw)


def body(p, tree):
    return {'tree': tree, 'head': p['head'], 'into': p['into'], 'into_head': p['into_head']}


def press(tc, rid, sent, **kw):
    return tc.http('POST', '/v1/repositories/%s/worktrees/merge' % rid,
                   body=dict({'idempotency_key': ids.new_ulid()}, **sent), timeout=WAIT, **kw)


def looked(tc, rid):
    tree = tree_of(tc, rid)
    got = preview(tc, rid, tree)
    assert got.status == 200 and got.json()['status'] != 'refused', got.json()
    return tree, got.json()


def events(tc):
    got = tc.http('GET', '/v1/events?after=0&limit=500').json()['events']
    return [e for e in got if e['type'] == 'repository.merged']


def files_of(root):
    # .archeus is Core's own folder, written whenever it likes
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob('*')
            if p.is_file() and not {'.git', '.archeus'} & set(p.relative_to(root).parts)}


def refused(tc, person, main, rid, why, tree=None):
    """The preview says *why*, the press is a conflict with the same words, and the target
    is byte for byte as it was."""
    tree = tree or tree_of(tc, rid)
    before = files_of(main), person.head(main) if _born(person, main) else ''
    p = preview(tc, rid, tree).json()
    assert p['status'] == 'refused' and why in p['why'], p
    sent = {'tree': tree, 'head': person.git(main, 'rev-parse', 'side').strip(), 'into': 'main',
            'into_head': before[1] or '0' * 40}
    r = press(tc, rid, sent)
    assert r.status == 409 and why in r.json()['detail']['why'], r.json()
    assert (files_of(main), person.head(main) if _born(person, main) else '') == before
    assert not events(tc)


def _born(person, main):
    return bool(person.git(main, 'rev-parse', '-q', '--verify', 'HEAD', check=False))


# ── rule 1, 7, 8, 9: a merge ──

def test_a_merge_is_one_commit_of_cores_own_and_nothing_else_happens(core, tmp_path):
    person, main, side, rid = make(core, tmp_path)
    for hook in ('pre-merge-commit', 'prepare-commit-msg', 'commit-msg', 'post-merge',
                 'post-commit', 'reference-transaction'):
        write(main, '.git/hooks/' + hook, '#!/bin/sh\ntouch "$0.ran"\n')
    base, theirs = person.head(main), person.head(side)
    tree, p = looked(core, rid)
    assert (p['status'], p['into'], p['branch'], p['commits'], p['files'], p['left_behind']) \
        == ('ok', 'main', 'side', 1, 2, 0), p
    r = press(core, rid, body(p, tree))
    assert r.status == 200, r.json()
    got = r.json()
    new = person.head(main)
    assert (got['outcome'], got['commit']) == ('merged', new), got
    assert 'Nothing was pushed' in got['says']
    assert person.git(main, 'log', '-1', '--format=%P|%an|%cn|%s').strip() == \
        '%s %s|Archeus|Archeus|archeus: merge branch side' % (base, theirs)
    assert person.status(main) == ''
    assert (main / 'a.txt').read_bytes() == b'one\ntwo\nthree\n'
    assert not list((main / '.git' / 'hooks').glob('*.ran'))
    assert side.is_dir() and person.head(side) == theirs
    e, = events(core)
    assert e['payload'] == {'branch': 'side', 'into': 'main', 'commit': new}
    assert e['subject'] == {'kind': 'repository', 'id': rid}
    # asked again (the answer was lost): the same answer, no second commit or event
    again = press(core, rid, body(p, tree))
    assert again.status == 200 and again.json()['commit'] == new, again.json()
    assert person.head(main) == new and len(events(core)) == 1


def test_a_paired_admin_device_may_and_a_control_device_may_not(remote, tmp_path, monkeypatch):
    person, main, _side, rid = make(remote, tmp_path)
    tree = tree_of(remote, rid)
    head, host = person.head(main), {'Host': TUNNEL}
    control = _paired(remote, auth.PAIR_SCOPES)          # everything a phone gets, not admin
    p = preview(remote, rid, tree).json()
    sent = dict(body(p, tree), idempotency_key='k1')
    path = '/v1/repositories/%s/worktrees/merge' % rid
    assert preview(remote, rid, tree, token=control, headers=host).status == 403
    assert remote.http('POST', path, body=sent, token=control, headers=host, timeout=WAIT).status == 403
    assert person.head(main) == head and not events(remote)
    # a pairing grants `admin` only when this computer ticks it: the test widens the code's grant
    mint = remote.core.api.pairing.mint
    monkeypatch.setattr(remote.core.api.pairing, 'mint',
                        lambda grant: mint(dict(grant, scopes=list(auth.SCOPES))))
    admin = _paired(remote, auth.PAIR_SCOPES)
    assert preview(remote, rid, tree, token=admin, headers=host).json()['status'] == 'ok'
    r = remote.http('POST', path, body=sent, token=admin, headers=host, timeout=WAIT)
    assert r.status == 200 and r.json()['outcome'] == 'merged', r.json()


def test_a_branch_name_that_holds_a_secret_is_masked_everywhere(core, tmp_path):
    person, main, side, rid = make(core, tmp_path)
    secret = 'sk-ant-api03-' + 'Q' * 40
    person.git(side, 'branch', '-m', secret)
    tree, p = looked(core, rid)
    r = press(core, rid, body(p, tree)).json()
    assert r['outcome'] == 'merged', r
    e, = events(core)
    for said in (p['branch'], p['confirm'], r['says'], str(e['payload'])):
        assert secret not in said and 'Q' * 20 not in said, said
    assert secret in person.git(main, 'log', '-1', '--format=%s')      # theirs, as it is


def test_a_folder_of_tracked_files_that_is_a_junction_is_not_read_through(core, tmp_path):
    import _winapi
    import shutil
    person, main, _side, rid = make(core, tmp_path,
                                    files={'a.txt': 'one\ntwo\n', 'd/in.txt': 'i\n'})
    elsewhere = tmp_path / 'elsewhere'
    shutil.move(str(main / 'd'), str(elsewhere))
    _winapi.CreateJunction(str(elsewhere), str(main / 'd'))
    p = preview(core, rid, tree_of(core, rid)).json()
    assert p['status'] == 'refused' and 'junction' in p['why'], p


def test_uncommitted_work_in_the_source_stays_there_and_is_counted(core, tmp_path):
    person, main, side, rid = make(core, tmp_path)
    write(side, 'a.txt', 'edited, not committed\n')
    write(side, 'loose.txt', 'never added\n')
    tree, p = looked(core, rid)
    assert (p['status'], p['left_behind']) == ('ok', 2), p
    assert press(core, rid, body(p, tree)).json()['outcome'] == 'merged'
    assert not (main / 'loose.txt').exists()
    assert (side / 'a.txt').read_bytes() == b'edited, not committed\n'
    assert person.head(side) == p['head']


# ── rule 2: anything moved since ──

@pytest.mark.parametrize('which', ['target', 'source'])
def test_a_head_that_moved_since_it_was_seen_is_a_conflict(core, tmp_path, which):
    person, main, side, rid = make(core, tmp_path)
    tree, p = looked(core, rid)
    commit(person, main if which == 'target' else side, {'late.txt': 'late\n'})
    head = person.head(main)
    r = press(core, rid, body(p, tree))
    assert r.status == 409 and 'moved' in r.json()['detail']['why'], r.json()
    assert person.head(main) == head and not events(core)


def test_a_target_that_moves_between_the_read_and_the_merge_is_left_alone(core, tmp_path,
                                                                         monkeypatch):
    person, main, _side, rid = make(core, tmp_path)
    tree, p = looked(core, rid)
    real = merge._looked

    def then_moved(*a, **k):
        got = real(*a, **k)
        commit(person, main, {'late.txt': 'late\n'})
        return got
    monkeypatch.setattr(merge, '_looked', then_moved)
    r = press(core, rid, body(p, tree))
    assert r.status == 409 and 'moved' in r.json()['detail']['why'], r.json()
    assert person.git(main, 'log', '-1', '--format=%s').strip() == 'change'
    assert not events(core)


# ── rule 3: refused before git is asked to merge ──

def test_refused_a_target_with_changes_or_without_a_branch(core, tmp_path):
    person, main, _side, rid = make(core, tmp_path)
    write(main, 'a.txt', 'mine\n')
    refused(core, person, main, rid, 'uncommitted changes')
    person.git(main, 'add', 'a.txt')
    refused(core, person, main, rid, 'uncommitted changes')
    write(main, 'a.txt', 'one\ntwo\n')       # staged only
    refused(core, person, main, rid, 'uncommitted changes')
    person.git(main, 'reset', '-q')
    person.git(main, 'checkout', '-q', '--detach')
    refused(core, person, main, rid, 'not on a branch')
    person.git(main, 'checkout', '-q', '--orphan', 'unborn')
    refused(core, person, main, rid, 'no commit')


@pytest.mark.parametrize('mark', ['MERGE_HEAD', 'CHERRY_PICK_HEAD', 'REVERT_HEAD', 'BISECT_LOG',
                                  'rebase-merge/head-name', 'rebase-apply/next',
                                  'sequencer/todo', 'index.lock'])
def test_refused_an_unfinished_operation_which_stays_as_it_was(core, tmp_path, mark):
    person, main, side, rid = make(core, tmp_path)
    write(main, '.git/' + mark, person.head(side) + '\n')
    tree = tree_of(core, rid)
    refused(core, person, main, rid, 'unfinished', tree)
    assert (main / '.git' / mark).read_bytes() == (person.head(side) + '\n').encode() \
        if mark != 'MERGE_HEAD' else (main / '.git' / mark).exists()


def test_refused_itself_nothing_to_merge_and_a_gone_folder(core, tmp_path):
    person, main, side, rid = make(core, tmp_path)
    refused(core, person, main, rid, 'main worktree', tree_of(core, rid, 'repo'))
    person.git(main, 'merge', '-q', '--ff-only', 'side')
    refused(core, person, main, rid, 'Nothing to merge')
    tree = tree_of(core, rid)
    import shutil
    shutil.rmtree(side)
    refused(core, person, main, rid, 'cannot be read', tree)


def test_refused_off_windows_and_with_a_repository_inside(core, tmp_path, monkeypatch):
    person, main, _side, rid = make(core, tmp_path)
    inner = main / 'inner'
    commit_in = Person(tmp_path)
    inner.mkdir()
    commit_in.git(inner, 'init', '-q')
    commit(commit_in, inner, {'i.txt': 'i\n'})
    person.git(main, 'add', 'inner')
    person.git(main, 'commit', '-qm', 'gitlink')
    refused(core, person, main, rid, 'repository inside')
    monkeypatch.setattr(worktrees, 'WINDOWS', False)
    refused(core, person, main, rid, 'Windows only')


def test_refused_in_use_by_an_execution_or_a_mission(core, tmp_path, monkeypatch):
    person, main, side, rid = make(core, tmp_path)
    real = worktrees.recorded
    for used in (side, main):
        monkeypatch.setattr(worktrees, 'recorded', lambda conn, repo_id, used=used: (
            real(conn, repo_id)[0], [(str(used), {'id': 'x'})], []))
        refused(core, person, main, rid, 'in use')
    monkeypatch.setattr(worktrees, 'recorded', real)
    mid = 'mission_01J0000000000000000000000A'
    monkeypatch.setattr(merge, '_open_missions', lambda conn: [mid])
    person.git(side, 'checkout', '-q', '-b', 'archeus/%s.one' % mid)
    refused(core, person, main, rid, 'in use')


def test_refused_a_file_of_ones_own_in_the_way_even_an_ignored_one(core, tmp_path):
    person, main, _side, rid = make(
        core, tmp_path, files={'a.txt': 'one\n', '.gitignore': 'secret.env\n'},
        theirs={'secret.env': 'theirs\n'})
    write(main, 'secret.env', 'PRECIOUS\n')
    refused(core, person, main, rid, 'secret.env')
    assert (main / 'secret.env').read_bytes() == b'PRECIOUS\n'


# ── the person's checkout stays clean, or nothing is done ──

CRLF = '[core]\n\tautocrlf = true\n'


@pytest.mark.parametrize('where', ['global', 'system'])
def test_line_endings_set_only_in_the_persons_own_settings_are_written_as_theirs(
        core, tmp_path, where):
    person, main, _side, rid = make(core, tmp_path, config=CRLF)
    assert (main / 'a.txt').read_bytes() == b'one\r\ntwo\r\n'
    if where == 'system':
        (tmp_path / 'system.gitconfig').write_text(CRLF)
        person.config.write_text('')
    for f in ('a.txt', 'b.txt'):            # a stat git trusts must not hide them
        os.utime(main / f, (1000, 1000))
    person.git(main, 'update-index', '-q', '--refresh')
    person.config.write_text(CRLF if where == 'global' else '')
    tree, p = looked(core, rid)
    assert press(core, rid, body(p, tree)).json()['outcome'] == 'merged'
    assert (main / 'a.txt').read_bytes() == b'one\r\ntwo\r\nthree\r\n'
    assert (main / 'new.txt').read_bytes() == b'new\r\n'
    person.config.write_text(CRLF)
    assert person.status(main) == ''


def test_line_endings_set_in_the_repository_are_written_as_the_person_writes_them(core,
                                                                                 tmp_path):
    person, main, _side, rid = make(core, tmp_path, config=CRLF)
    person.git(main, 'config', 'core.autocrlf', 'true')
    tree, p = looked(core, rid)
    assert press(core, rid, body(p, tree)).json()['outcome'] == 'merged'
    assert (main / 'a.txt').read_bytes() == b'one\r\ntwo\r\nthree\r\n'
    assert (main / 'new.txt').read_bytes() == b'new\r\n'
    assert person.status(main) == ''


@pytest.mark.parametrize('attrs, theirs, why, autocrlf', [
    ('*.bat text eol=crlf\n', {'n.bat': 'echo\n'}, 'eol', False),
    ('*.txt eol=lf\n', None, 'eol', True),
    ('*.txt -text\n', None, 'text', True),
    ('*.txt -crlf\n', None, 'crlf', True),
    ('*.txt filter=lfs\n', None, 'filter', False),
    ('*.u16 working-tree-encoding=UTF-16LE-BOM\n', {'n.u16': 'hi\n'.encode('utf-16')},
     'working-tree-encoding', False),
    ('*.txt ident\n', None, 'ident', False),
])
def test_refused_a_setting_that_would_write_other_bytes(core, tmp_path, attrs, theirs, why,
                                                        autocrlf):
    person, main, _side, rid = make(core, tmp_path, attrs=attrs, theirs=theirs,
                                    files={'a.bin': b'1'} if theirs else None)
    if autocrlf:
        person.git(main, 'config', 'core.autocrlf', 'true')
        for f in ('a.txt', 'b.txt'):
            write(main, f, (main / f).read_bytes().replace(b'\n', b'\r\n'))
    refused(core, person, main, rid, why)


def test_a_file_committed_with_windows_line_endings_is_not_a_change(core, tmp_path):
    person, main, _side, rid = make(core, tmp_path,
                                    files={'a.txt': 'one\ntwo\n', 'w.txt': b'w\r\n'})
    person.git(main, 'config', 'core.autocrlf', 'true')
    os.remove(main / 'a.txt')                       # checked out again, now with CRLF
    person.git(main, 'checkout', '-q', '.')
    assert (main / 'a.txt').read_bytes() == b'one\r\ntwo\r\n'
    tree, p = looked(core, rid)
    assert p['status'] == 'ok', p
    assert press(core, rid, body(p, tree)).json()['outcome'] == 'merged'
    assert person.status(main) == ''


def test_a_preview_that_runs_out_of_time_says_so(core, tmp_path, monkeypatch):
    person, main, _side, rid = make(core, tmp_path)
    tree = tree_of(core, rid)
    monkeypatch.setattr(merge, 'SECONDS', 0)
    p = preview(core, rid, tree).json()
    assert p['status'] == 'refused' and 'time limit' in p['why'], p


def test_attributes_that_change_no_byte_do_not_refuse(core, tmp_path):
    person, main, _side, rid = make(core, tmp_path, attrs='* text=auto\n*.sh text eol=lf\n',
                                    config='[core]\n\tautocrlf = false\n\teol = lf\n')
    tree, p = looked(core, rid)
    assert press(core, rid, body(p, tree)).json()['outcome'] == 'merged'
    assert person.status(main) == ''


# ── rule 5: a conflict, and what cannot be confirmed ──

def _clashing(core, tmp_path):
    person, main, side, rid = make(core, tmp_path)
    commit(person, main, {'a.txt': 'mine\n'})
    return person, main, side, rid


def test_a_conflict_names_the_files_and_changes_nothing(core, tmp_path):
    person, main, _side, rid = _clashing(core, tmp_path)
    before = files_of(main), person.head(main)
    tree, p = looked(core, rid)
    assert p['status'] == 'conflict' and p['conflicts'] == ['a.txt'], p
    r = press(core, rid, body(p, tree)).json()
    assert (r['outcome'], r['files']) == ('conflict', ['a.txt']), r
    assert (files_of(main), person.head(main)) == before
    assert not (main / '.git' / 'MERGE_HEAD').exists() and not events(core)


@pytest.mark.parametrize('broken', ['merge', 'head'])
def test_what_cannot_be_confirmed_is_said_so(core, tmp_path, monkeypatch, broken):
    person, main, _side, rid = make(core, tmp_path)
    tree, p = looked(core, rid)
    real, ran = local._project_git, []

    def fails(root, args, *a, **k):
        if '--ff-only' in args:
            ran.append(1)
            if broken == 'merge':
                return None                  # a timeout answers so
        if broken == 'head' and ran and 'symbolic-ref' in args and '--ff-only' not in args:
            return None
        return real(root, args, *a, **k)
    monkeypatch.setattr(local, '_project_git', fails)
    r = press(core, rid, body(p, tree))
    assert r.status == 200 and r.json()['outcome'] == 'unconfirmed', r.json()
    says = r.json()['says'].lower()
    assert 'not confirmed' in says and 'nothing was changed' not in says, says
    assert not events(core)


def test_a_merge_opened_by_the_person_after_the_reads_is_never_aborted(core, tmp_path,
                                                                       monkeypatch):
    person, main, _side, rid = make(core, tmp_path)
    person.git(main, 'branch', 'other')
    other = tmp_path / 'other'
    person.git(main, 'worktree', 'add', '-q', str(other), 'other')
    commit(person, other, {'o.txt': 'o\n'})
    tree, p = looked(core, rid)
    real = merge._looked

    def then_merging(*a, **k):
        got = real(*a, **k)
        person.git(main, 'merge', '-q', '--no-ff', '--no-commit', 'other')
        return got
    monkeypatch.setattr(merge, '_looked', then_merging)
    r = press(core, rid, body(p, tree))
    assert r.status == 409 and 'unfinished' in r.json()['detail']['why'], r.json()
    assert (main / '.git' / 'MERGE_HEAD').exists() and (main / 'o.txt').exists()


def test_a_merge_opened_as_git_is_asked_is_left_and_not_confirmed(core, tmp_path,
                                                                  monkeypatch):
    person, main, _side, rid = make(core, tmp_path)
    person.git(main, 'branch', 'other')
    other = tmp_path / 'other'
    person.git(main, 'worktree', 'add', '-q', str(other), 'other')
    commit(person, other, {'o.txt': 'o\n'})
    tree, p = looked(core, rid)
    real = local._project_git

    def theirs_first(root, args, *a, **k):
        if '--ff-only' in args:
            person.git(main, 'merge', '-q', '--no-ff', '--no-commit', 'other')
        return real(root, args, *a, **k)
    monkeypatch.setattr(local, '_project_git', theirs_first)
    r = press(core, rid, body(p, tree))
    assert r.status == 200 and r.json()['outcome'] == 'unconfirmed', r.json()
    assert (main / '.git' / 'MERGE_HEAD').read_text().strip() == person.head(other)
    assert (main / 'o.txt').exists() and not events(core)


# ── rule 6: one at a time; rule 8: the repository's merge options ──

def test_a_second_merge_on_the_repository_is_refused_while_one_runs(core, tmp_path, monkeypatch):
    person, main, _side, rid = make(core, tmp_path)
    tree, p = looked(core, rid)
    real, inner = merge._looked, []

    def meanwhile(*a, **k):
        if not inner:
            inner.append(None)
            inner[0] = press(core, rid, body(p, tree))
        return real(*a, **k)
    monkeypatch.setattr(merge, '_looked', meanwhile)
    assert press(core, rid, body(p, tree)).json()['outcome'] == 'merged'
    assert inner[0].status == 409 and 'running' in inner[0].json()['detail']['why']
    assert len(events(core)) == 1


@pytest.mark.parametrize('option', ['--strategy=ours', '--no-commit', '--squash'])
def test_the_repositorys_merge_options_do_not_change_what_is_merged(core, tmp_path, option):
    person, main, side, rid = make(core, tmp_path)
    person.git(main, 'config', 'branch.main.mergeOptions', option)
    tree, p = looked(core, rid)
    assert press(core, rid, body(p, tree)).json()['outcome'] == 'merged'
    assert (main / 'new.txt').exists() and person.status(main) == ''
    assert person.head(side) in person.git(main, 'log', '-1', '--format=%P')


# ── review round: what a person could lose ──

def plumbed(person, main, entries, branch='side'):
    """A commit on *branch* whose tree adds *entries* (name: bytes or a nested dict), made
    with git's plumbing so that no name has to exist on this disk."""
    def tree(at, entries):
        rows = {}
        if at:
            for line in person.git(main, 'ls-tree', '-z', at).split('\0')[:-1]:
                meta, name = line.split('\t', 1)
                rows[name] = meta
        for name, what in entries.items():
            if isinstance(what, dict):
                rows[name] = '040000 tree ' + tree(None, what)
            else:
                oid = person.git(main, 'hash-object', '-w', '--stdin', stdin=what).strip()
                rows[name] = '100644 blob ' + oid
        return person.git(main, 'mktree', '-z', stdin=''.join(
            '%s\t%s\0' % (meta, name) for name, meta in rows.items()).encode()).strip()
    new = person.git(main, 'commit-tree', tree(branch + '^{tree}', entries), '-p', branch,
                     '-m', 'plumbed').strip()
    person.git(main, 'update-ref', 'refs/heads/' + branch, new)


def seen(tc, rid, tree=None):
    got = preview(tc, rid, tree or tree_of(tc, rid))
    assert got.status == 200, got.json()
    return got.json()


def untouched(tc, person, main, rid, sent, why):
    before = files_of(main), person.head(main)
    r = press(tc, rid, sent)
    assert r.status == 409 and why in r.json()['detail']['why'], r.json()
    assert (files_of(main), person.head(main)) == before and not events(tc)


def test_an_ignored_file_made_after_the_reads_is_not_overwritten(core, tmp_path, monkeypatch):
    person, main, _side, rid = make(core, tmp_path,
                                    files={'a.txt': 'one\n', '.gitignore': 'secret.env\n'},
                                    theirs={'secret.env': 'theirs\n'})
    tree, p = looked(core, rid)
    head, real = person.head(main), merge._looked

    def then_made(*a, **k):
        got = real(*a, **k)
        write(main, 'secret.env', 'PRECIOUS\n')
        return got
    monkeypatch.setattr(merge, '_looked', then_made)
    r = press(core, rid, body(p, tree))
    assert (main / 'secret.env').read_bytes() == b'PRECIOUS\n'
    assert r.status == 409 and 'Nothing was changed' in r.json()['detail']['why'], r.json()
    assert person.head(main) == head and not events(core)


def test_a_name_that_only_python_folds_into_a_tracked_one_is_still_ones_own(core, tmp_path):
    person, main, _side, rid = make(
        core, tmp_path, files={'strasse.txt': 'tracked\n', '.gitignore': 'stra\u00dfe.txt\n'},
        theirs={'stra\u00dfe.txt': 'theirs\n'})
    write(main, 'stra\u00dfe.txt', 'PRECIOUS\n')
    refused(core, person, main, rid, 'e.txt')
    assert (main / 'stra\u00dfe.txt').read_bytes() == b'PRECIOUS\n'


def test_no_program_named_in_the_repository_settings_runs(core, tmp_path):
    person, main, _side, rid = make(core, tmp_path)
    commit(person, main, {'m.txt': 'm\n'})      # signed below: it must keep a parent
    raw = person.git(main, 'cat-file', 'commit', 'HEAD')
    head, _, message = raw.partition('\n\n')
    signed = '%s\ngpgsig -----BEGIN PGP SIGNATURE-----\n \n abc\n -----END PGP SIGNATURE-----' \
        '\n\n%s' % (head, message)
    new = person.git(main, 'hash-object', '-t', 'commit', '-w', '--stdin',
                     stdin=signed.encode()).strip()
    person.git(main, 'update-ref', 'refs/heads/main', new)
    ran = tmp_path / 'ran'
    write(tmp_path, 'gpg.sh', '#!/bin/sh\necho x > "%s"\n' % ran.as_posix())
    person.git(main, 'config', 'log.showSignature', 'true')
    person.git(main, 'config', 'gpg.program', (tmp_path / 'gpg.sh').as_posix())
    person.git(main, 'log', '-1', 'HEAD', check=False)
    assert ran.exists(), 'the trap itself does not work'
    ran.unlink()
    LocalNode.project_git(str(main), ['log', '-1', 'HEAD'])
    assert not ran.exists()
    p = seen(core, rid)
    assert p['status'] == 'ok', p['why']
    assert press(core, rid, body(p, tree_of(core, rid))).json()['outcome'] == 'merged'
    assert not ran.exists()


@pytest.mark.parametrize('name', ['..\\..\\outside\\mine.txt', 'C:mine.txt', 'a?b', 'dot.',
                                  'aux', 'git~1'])
def test_a_name_windows_cannot_safely_hold_is_refused_before_it_is_looked_at(
        core, tmp_path, monkeypatch, name):
    person, main, _side, rid = make(core, tmp_path / 'deep')
    write(tmp_path, 'outside/mine.txt', 'mine\n')
    plumbed(person, main, {name: {'hooks': {'x': b'x\n'}}} if name == 'git~1'
            else {name: b'theirs\n'})
    person.git(main, 'config', 'core.protectNTFS', 'false')
    looked_at, real = [], os.lstat

    def spy(path, *a, **k):
        looked_at.append(str(path))
        return real(path, *a, **k)
    monkeypatch.setattr(os, 'lstat', spy)
    p = seen(core, rid)
    monkeypatch.setattr(os, 'lstat', real)
    assert p['status'] == 'refused' and 'safely' in p['why'], p
    assert name not in p['why']
    assert not [x for x in looked_at if x.endswith(name)], looked_at
    assert not (main / '.git' / 'hooks' / 'x').exists()


def test_a_nested_repository_named_out_of_the_folder_is_not_looked_at(core, tmp_path):
    person, main, side, rid = make(core, tmp_path / 'deep')
    elsewhere = side / 'x' / 'elsewhere'
    elsewhere.mkdir(parents=True)
    person.git(elsewhere, 'init', '-q')
    person.git(side, 'config', 'core.protectNTFS', 'false')
    person.git(side, 'update-index', '--add', '--cacheinfo',
               '160000,%s,x\\elsewhere' % person.head(main))
    p = seen(core, rid)
    assert p['status'] == 'refused' and 'safely' in p['why'], p


def test_the_guarded_call_pins_the_name_protections(core, tmp_path):
    person, main, _side, _rid = make(core, tmp_path)
    for key in ('core.protectNTFS', 'core.protectHFS'):
        person.git(main, 'config', key, 'false')
        r = LocalNode.project_git(str(main), ['config', '--bool', '--get', key])
        assert r.stdout.strip() == 'true', key


TEN = ''.join('line %d\n' % n for n in range(10))


@pytest.mark.parametrize('rule', ['-merge', 'binary', 'merge=ours'])
def test_a_merge_attribute_is_not_merged_over(core, tmp_path, rule):
    person, main, _side, rid = make(core, tmp_path, attrs='*.lock %s\n' % rule,
                                    files={'x.lock': TEN},
                                    theirs={'x.lock': TEN.replace('line 9', 'theirs')})
    commit(person, main, {'x.lock': TEN.replace('line 0', 'mine')})
    refused(core, person, main, rid, 'merge')


def test_a_merge_attribute_on_a_file_one_side_changed_does_not_refuse(core, tmp_path):
    person, main, _side, rid = make(core, tmp_path, attrs='*.lock -merge\n',
                                    files={'x.lock': TEN},
                                    theirs={'x.lock': TEN.replace('line 9', 'theirs')})
    assert looked(core, rid)[1]['status'] == 'ok'


@pytest.mark.parametrize('where, rule', [
    ('set', '*.big filter=up'), ('default', '*.big filter=up'), ('set', '*.big text eol=crlf'),
    ('set', '*.big -merge')])
def test_refused_attributes_in_the_persons_own_files(core, tmp_path, where, rule):
    person, main, _side, rid = make(core, tmp_path, theirs={'x.big': 'big\n'})
    path = tmp_path / ('mine.attributes' if where == 'set' else '.config/git/attributes')
    write(tmp_path, str(path.relative_to(tmp_path)), '# a comment\n%s\n' % rule)
    if where == 'set':
        person.config.write_text('[core]\n\tattributesFile = %s\n' % path.as_posix())
    refused(core, person, main, rid, 'your own git attributes')


def test_an_own_attributes_file_too_large_to_read_whole_refuses(core, tmp_path):
    person, main, _side, rid = make(core, tmp_path, theirs={'x.big': 'big\n'})
    write(tmp_path, '.config/git/attributes', '# %s\n*.big -merge\n' % ('x' * (1 << 20)))
    refused(core, person, main, rid, 'Your own git settings could not be read')


def test_attributes_of_ones_own_that_change_no_byte_do_not_refuse(core, tmp_path):
    person, main, _side, rid = make(core, tmp_path)
    write(tmp_path, '.config/git/attributes', '*.doc diff=word\n')
    assert looked(core, rid)[1]['status'] == 'ok'


def test_the_persons_git_is_asked_without_any_git_variable_of_cores(monkeypatch, tmp_path):
    monkeypatch.setenv('GIT_CONFIG_GLOBAL', str(tmp_path / 'x'))
    monkeypatch.setenv('GIT_DIR', str(tmp_path))
    monkeypatch.setenv('HOME', str(tmp_path))
    env = PERSON_ENV()
    assert env['HOME'] == str(tmp_path) and not [k for k in env if k.startswith('GIT_')], env


def test_refused_a_text_file_git_would_write_with_crlf_for_the_person(core, tmp_path):
    person, main, _side, rid = make(core, tmp_path, attrs='*.txt text=auto\n',
                                    files={'a.bin': b'\0'}, theirs={'n.txt': 'x\n'})
    refused(core, person, main, rid, 'text')


def test_a_picture_marked_binary_is_merged(core, tmp_path):
    png = b'\x89PNG\r\n\x1a\n\0\0\n'
    person, main, _side, rid = make(core, tmp_path, attrs='*.png binary\n',
                                    theirs={'p.png': png}, files={'a.bin': b'\0'},
                                    config=CRLF)
    tree, p = looked(core, rid)
    assert press(core, rid, body(p, tree)).json()['outcome'] == 'merged'
    assert (main / 'p.png').read_bytes() == png and person.status(main) == ''


def test_refused_when_the_main_worktree_is_not_a_folder_of_the_project(core, tmp_path):
    person = Person(tmp_path)
    main, side = tmp_path / 'repo', tmp_path / 'side'
    main.mkdir()
    person.git(main, 'init', '-q', '-b', 'main')
    commit(person, main, {'a.txt': 'a\n'})
    person.git(main, 'worktree', 'add', '-q', '-b', 'side', str(side))
    commit(person, side, {'n.txt': 'n\n'})
    r = _post(core, '/v1/projects', {'name': 'only-side', 'root_paths': [str(side)]})
    assert r.status == 200, r.json()
    rid = core.http('GET', '/v1/projects/%s' % r.json()['project']['id']).json()[
        'repositories'][0]['id']
    refused(core, person, main, rid, 'not inside one of this project')


def test_the_confirmation_names_the_folder_written_to(core, tmp_path):
    _person, _main, _side, rid = make(core, tmp_path, name='written-here')
    p = looked(core, rid)[1]
    assert 'written-here' in p['confirm'], p['confirm']


def test_a_tag_named_like_a_branch_changes_nothing(core, tmp_path):
    person, main, _side, rid = make(core, tmp_path)
    person.git(main, 'tag', 'main')
    person.git(main, 'tag', 'side', 'side')
    tree, p = looked(core, rid)
    r = press(core, rid, body(p, tree))
    assert r.status == 200 and r.json()['outcome'] == 'merged', r.json()


def test_a_key_used_again_for_another_merge_stops_before_git(core, tmp_path):
    person, main, side, rid = make(core, tmp_path)
    tree, p = looked(core, rid)
    assert press(core, rid, dict(body(p, tree), idempotency_key='k')).json()['outcome'] == 'merged'
    commit(person, side, {'more.txt': 'more\n'})
    head = person.head(main)
    tree, p = looked(core, rid)
    r = press(core, rid, dict(body(p, tree), idempotency_key='k'))
    assert r.status == 400 and person.head(main) == head, r.json()


def test_a_merge_that_could_not_be_recorded_is_still_said_to_be_merged(core, tmp_path,
                                                                       monkeypatch):
    person, main, _side, rid = make(core, tmp_path)
    tree, p = looked(core, rid)

    def broken(tx, **kw):
        raise RuntimeError('disk full')
    monkeypatch.setattr(merge, 'record', broken)
    r = press(core, rid, body(p, tree))
    assert r.status == 200, r.json()
    got = r.json()
    assert (got['outcome'], got['commit']) == ('merged', person.head(main)), got
    assert 'not recorded in Archeus' in got['says']


def test_a_commit_with_another_tree_is_not_taken_for_the_merge(core, tmp_path):
    person, main, _side, rid = make(core, tmp_path)
    tree, p = looked(core, rid)
    other = person.git(main, 'commit-tree', 'main^{tree}', '-p', 'main', '-p', 'side', '-m',
                       'archeus: merge branch side').strip()
    person.git(main, 'update-ref', 'refs/heads/main', other)
    untouched(core, person, main, rid, body(p, tree), 'Nothing to merge')


def test_the_preview_reads_only_what_the_index_does_not_remember(core, tmp_path, monkeypatch):
    person, main, _side, rid = make(core, tmp_path)
    for f in ('a.txt', 'b.txt'):
        os.utime(main / f, (1000, 1000))
    person.git(main, 'update-index', '-q', '--refresh')
    real, hashed = local._project_git, []

    def spy(root, args, *a, **k):
        if 'hash-object' in args:
            hashed.append(k.get('stdin') or '')
        return real(root, args, *a, **k)
    monkeypatch.setattr(local, '_project_git', spy)
    tree, p = looked(core, rid)
    assert p['status'] == 'ok' and 'b.txt' not in ''.join(hashed), hashed
    assert press(core, rid, body(p, tree)).json()['outcome'] == 'merged'
    assert 'b.txt' in ''.join(hashed), hashed


def test_refused_a_path_too_long_for_the_persons_git(core, tmp_path):
    person, main, _side, rid = make(core, tmp_path)
    plumbed(person, main, {'d' * 90: {'e' * 90: {'f' * 90: b'deep\n'}}})
    refused(core, person, main, rid, 'core.longpaths')
    person.git(main, 'config', 'core.longpaths', 'true')
    tree, p = looked(core, rid)
    assert press(core, rid, body(p, tree)).json()['outcome'] == 'merged'
    assert person.status(main) == ''


def test_worktree_configuration_without_its_file_is_said_as_it_is(core, tmp_path):
    person, main, _side, rid = make(core, tmp_path)
    tree = tree_of(core, rid)
    person.git(main, 'config', 'extensions.worktreeConfig', 'true')
    p = seen(core, rid, tree)
    assert p['status'] == 'refused' and 'config.worktree' in p['why'], p
    assert 'repository inside' not in p['why'].lower(), p


def test_the_repositorys_merge_log_does_not_add_to_the_message(core, tmp_path):
    person, main, _side, rid = make(core, tmp_path)
    person.git(main, 'config', 'merge.log', 'true')
    tree, p = looked(core, rid)
    assert press(core, rid, body(p, tree)).json()['outcome'] == 'merged'
    assert person.git(main, 'log', '-1', '--format=%B').strip() == 'archeus: merge branch side'


# ── guards a removal of which no test noticed ──

def test_refused_a_filled_repository_in_the_source(core, tmp_path):
    person, main, side, rid = make(core, tmp_path)
    inner = side / 'inner'
    inner.mkdir()
    person.git(inner, 'init', '-q')
    commit(person, inner, {'i.txt': 'i\n'})
    person.git(side, 'add', 'inner')
    refused(core, person, main, rid, 'repository inside')


@pytest.mark.parametrize('what', ['junction', 'file'])
def test_refused_something_of_ones_own_where_a_folder_must_be(core, tmp_path, what):
    import _winapi
    person, main, _side, rid = make(core, tmp_path,
                                    files={'a.txt': 'a\n', '.gitignore': 'newdir\n'},
                                    theirs={'newdir/x.txt': 'theirs\n'})
    if what == 'file':
        write(main, 'newdir', 'PRECIOUS\n')
    else:
        (tmp_path / 'elsewhere').mkdir()
        _winapi.CreateJunction(str(tmp_path / 'elsewhere'), str(main / 'newdir'))
    refused(core, person, main, rid, 'in the way')


def test_a_source_that_moves_between_the_read_and_the_merge_stops_it(core, tmp_path,
                                                                     monkeypatch):
    person, main, side, rid = make(core, tmp_path)
    tree, p = looked(core, rid)
    head, real = person.head(main), merge._looked

    def then_moved(*a, **k):
        got = real(*a, **k)
        commit(person, side, {'late.txt': 'late\n'})
        return got
    monkeypatch.setattr(merge, '_looked', then_moved)
    r = press(core, rid, body(p, tree))
    assert r.status == 409 and 'moved' in r.json()['detail']['why'], r.json()
    assert person.head(main) == head


def test_refused_a_target_with_an_equals_sign_and_a_head_that_is_not_hex(core, tmp_path):
    person, main, _side, rid = make(core, tmp_path)
    tree, p = looked(core, rid)
    for head in ('', 'HEAD~1__'):        # an empty one would agree with any commit
        r = press(core, rid, dict(body(p, tree), head=head))
        assert r.status == 400, r.json()
    assert person.head(main) == p['into_head']
    person.git(main, 'branch', '-m', 'a=b')
    assert '=' in seen(core, rid)['why']


def test_only_a_user_device_is_recorded_as_merging():
    from types import SimpleNamespace

    from archeus.core.application import errors
    with pytest.raises(errors.NotPermitted):
        merge.record(None, actor=SimpleNamespace(kind='agent_run'), repository_id='r',
                     tree='t', head='h', into='main', into_head='i',
                     derived={'branch': 'side', 'commit': 'c'})


def test_a_directory_rename_does_not_move_a_new_file(core, tmp_path):
    person, main, _side, rid = make(core, tmp_path, files={'d/a.txt': 'a\n' * 5},
                                    theirs={'d/new.txt': 'n\n'})
    person.git(main, 'config', 'merge.directoryRenames', 'true')
    person.git(main, 'mv', 'd', 'e')
    person.git(main, 'commit', '-qm', 'renamed')
    tree, p = looked(core, rid)
    assert press(core, rid, body(p, tree)).json()['outcome'] == 'merged'
    assert (main / 'd' / 'new.txt').exists() and not (main / 'e' / 'new.txt').exists()


def test_refused_a_missions_folder_under_archeus_home(core, tmp_path, monkeypatch):
    from archeus.infra import paths
    person, main, side, rid = make(core, tmp_path)
    mid = 'mission_01J0000000000000000000000A'
    folder = os.path.join(paths.archeus_home(), 'worktrees', mid.split('_')[1], '_mission')
    os.makedirs(os.path.dirname(folder))
    person.git(main, 'worktree', 'move', str(side), folder)
    monkeypatch.setattr(merge, '_open_missions', lambda conn: [mid])
    trees = core.http('GET', '/v1/repositories/%s/worktrees' % rid).json()['trees']
    other = next(t['id'] for t in trees if not t['main'])
    assert 'in use' in seen(core, rid, other)['why']


def test_an_edit_made_after_the_reads_is_not_stashed_away(core, tmp_path, monkeypatch):
    person, main, _side, rid = make(core, tmp_path)
    person.git(main, 'config', 'merge.autoStash', 'true')
    tree, p = looked(core, rid)
    head, real = person.head(main), merge._looked

    def then_edited(*a, **k):
        got = real(*a, **k)
        write(main, 'a.txt', 'MINE\n')
        return got
    monkeypatch.setattr(merge, '_looked', then_edited)
    r = press(core, rid, body(p, tree))
    assert r.status == 409 and 'Nothing was changed' in r.json()['detail']['why'], r.json()
    assert (main / 'a.txt').read_bytes() == b'MINE\n' and person.head(main) == head
    assert not person.git(main, 'stash', 'list') and not events(core)


# ── second look: what was still open ──

SETS = {'autocrlf': '[core]\n\tautocrlf = false\n', 'eol': '[core]\n\teol = lf\n',
        'attributes': '[core]\n\tattributesFile = elsewhere\n',
        'include': '[include]\n\tpath = more\n',
        'includeif': '[includeIf "gitdir:x/"]\n\tpath = more\n',
        'broken': '[core\n', 'folder': None}


@pytest.mark.parametrize('where, what', [('global', w) for w in SETS] + [('system', 'autocrlf')])
def test_refused_a_conditional_include_that_could_change_what_is_written(core, tmp_path, where,
                                                                         what):
    person, main, _side, rid = make(core, tmp_path)
    if SETS[what] is None:                  # there, and cannot be read
        (tmp_path / 'cond.inc').mkdir()
    else:
        write(tmp_path, 'cond.inc', SETS[what])
    said = '[includeIf "gitdir:**/repo/"]\n\tpath = %s\n' % (
        'cond.inc' if where == 'global' else (tmp_path / 'cond.inc').as_posix())
    own = person.config if where == 'global' else tmp_path / 'system.gitconfig'
    tree = tree_of(core, rid)
    head = person.head(main)
    before = files_of(main)
    own.write_text(said)
    p = preview(core, rid, tree).json()
    assert p['status'] == 'refused' and 'conditional include' in p['why'], p
    r = press(core, rid, {'tree': tree, 'head': '0' * 40, 'into': 'main', 'into_head': head})
    assert r.status == 409, r.json()
    own.write_text('')
    assert (files_of(main), person.head(main)) == (before, head) and not events(core)


def test_a_conditional_include_of_other_settings_does_not_refuse(core, tmp_path):
    person, main, _side, rid = make(core, tmp_path)
    write(tmp_path, 'cond.inc', '[user]\n\temail = w@example.invalid\n')
    person.config.write_text('[includeIf "gitdir:**/repo/"]\n\tpath = ~/cond.inc\n')
    tree, p = looked(core, rid)
    assert press(core, rid, body(p, tree)).json()['outcome'] == 'merged'


def test_the_same_request_asked_again_is_given_the_same_answer(core, tmp_path):
    person, main, _side, rid = make(core, tmp_path)
    tree, p = looked(core, rid)
    sent = dict(body(p, tree), idempotency_key='k')
    first, again = press(core, rid, sent), press(core, rid, sent)
    assert first.status == 200 and again.status == 200, again.json()
    assert again.json() == first.json() and len(events(core)) == 1


@pytest.mark.parametrize('mode', ['file', 'gitlink'])
def test_a_name_in_the_main_index_is_judged_before_it_is_looked_at(core, tmp_path, monkeypatch,
                                                                   mode):
    person, main, _side, rid = make(core, tmp_path / 'deep')
    write(tmp_path, 'outside/.git/HEAD', 'x\n')
    target = (tmp_path / 'outside').as_posix()
    if mode == 'file':
        target += '/.git/HEAD'
    # sorts where the name it is swapped for does: git dies of an unordered index
    stand_in = target[0] + '_' * (len(target) - 1)
    what = person.git(main, 'rev-parse', 'HEAD:a.txt' if mode == 'file' else 'HEAD').strip()
    person.git(main, 'update-index', '--add', '--cacheinfo',
               '%s,%s,%s' % ('100644' if mode == 'file' else '160000', what, stand_in))
    index = (main / '.git' / 'index').read_bytes()[:-20]
    assert index.count(stand_in.encode()) == 1
    index = index.replace(stand_in.encode(), target.encode())
    (main / '.git' / 'index').write_bytes(index + hashlib.sha1(index).digest())
    assert target in person.git(main, 'ls-files', '-s')
    looked_at = []

    def spy(real):
        def f(path, *a, **k):
            looked_at.append(str(path).replace('\\', '/'))
            return real(path, *a, **k)
        return f
    tree = tree_of(core, rid)
    for owner, name in ((os, 'lstat'), (os.path, 'isfile'), (os.path, 'lexists'), (os, 'stat')):
        monkeypatch.setattr(owner, name, spy(getattr(owner, name)))
    p = preview(core, rid, tree).json()
    monkeypatch.undo()
    assert not [x for x in looked_at if x.startswith(target)], p['why']
    assert p['status'] == 'refused' and 'safely' in p['why'], p


def test_a_preview_starts_few_git_processes(core, tmp_path, monkeypatch):
    """What makes a preview slow on a large repository is how often git is started: each
    start costs a tenth of a second and more on Windows."""
    person, main, _side, rid = make(core, tmp_path)
    tree = tree_of(core, rid)
    real, started = subprocess.run, []

    def spy(argv, *a, **k):
        if 'git' in os.path.basename(str(argv[0])):
            started.append(argv)
        return real(argv, *a, **k)
    monkeypatch.setattr(subprocess, 'run', spy)
    p = preview(core, rid, tree).json()
    monkeypatch.setattr(subprocess, 'run', real)
    assert p['status'] == 'ok', p
    assert len(started) <= MOST_STARTS, len(started)


def test_the_repositorys_identity_settings_do_not_sign_cores_commit(core, tmp_path):
    person, main, _side, rid = make(core, tmp_path)
    for who in ('user', 'author', 'committer'):
        person.git(main, 'config', who + '.name', 'Forged')
        person.git(main, 'config', who + '.email', 'forged@example.invalid')
    tree, p = looked(core, rid)
    assert press(core, rid, body(p, tree)).json()['outcome'] == 'merged'
    assert person.git(main, 'log', '-1', '--format=%an|%ae|%cn|%ce').strip() == \
        'Archeus|archeus@localhost|Archeus|archeus@localhost'


# ── third look ──

def test_a_conditional_include_of_a_file_that_is_not_there_does_not_refuse(core, tmp_path):
    person, main, _side, rid = make(core, tmp_path)
    person.config.write_text('[includeIf "gitdir:**/repo/"]\n\tpath = absent.inc\n')
    tree, p = looked(core, rid)             # git ignores it, so nothing can come of it
    assert press(core, rid, body(p, tree)).json()['outcome'] == 'merged'


def test_attributes_appearing_as_the_merge_is_foreseen_start_no_driver(core, tmp_path,
                                                                       monkeypatch):
    person, main, _side, rid = make(core, tmp_path, files={'a.txt': '1\n2\n3\n4\n5\n'},
                                    theirs={'a.txt': '1\n2\n3\n4\nfive\n'})
    commit(person, main, {'a.txt': 'one\n2\n3\n4\n5\n'})       # both changed: a content merge
    ran = tmp_path / 'ran'
    person.git(main, 'config', 'merge.x.driver', 'echo ran > "%s"' % ran.as_posix())
    tree = tree_of(core, rid)
    real, raced = subprocess.run, []

    def run(argv, *a, **kw):
        if 'merge-tree' in argv:            # written after the look for it, before git starts
            raced.append(write(main, '.git/info/attributes', '* merge=x\n'))
        return real(argv, *a, **kw)
    monkeypatch.setattr(subprocess, 'run', run)
    preview(core, rid, tree)
    assert raced and not ran.exists()


# ── attributes that exist only on this computer ──

RULE = '*.txt eol=crlf\n'


def _theirs_in_a_folder(core, tmp_path, **kw):
    return make(core, tmp_path, files={'a.txt': 'a\n'}, theirs={'sub/x.txt': 'theirs\n'}, **kw)


@pytest.mark.parametrize('where', ['local', 'relative', 'worktree'])
def test_refused_rules_in_the_repositorys_own_attributes_file(core, tmp_path, where):
    person, main, side, rid = _theirs_in_a_folder(core, tmp_path)
    write(tmp_path, 'own.attrs', RULE)
    value = '../own.attrs' if where == 'relative' else (tmp_path / 'own.attrs').as_posix()
    if where == 'worktree':
        person.git(main, 'config', 'extensions.worktreeConfig', 'true')
        person.git(side, 'config', '--worktree', 'core.abbrev', '12')    # each needs the file
    person.git(main, 'config', *(['--worktree'] if where == 'worktree' else []),
               'core.attributesFile', value)
    refused(core, person, main, rid, 'core.attributesFile')


@pytest.mark.parametrize('name, hidden', [('.gitattributes', True), ('.gitattributes', False),
                                          ('sub/.gitattributes', True)])
def test_refused_rules_in_an_attributes_file_git_does_not_track(core, tmp_path, name, hidden):
    person, main, _side, rid = _theirs_in_a_folder(core, tmp_path)
    if hidden:
        write(main, '.git/info/exclude', '.gitattributes\n')
    write(main, name, '*.txt filter=up\n')
    refused(core, person, main, rid, name)


@pytest.mark.parametrize('rules', [False, True])
@pytest.mark.parametrize('folder', ['~x', '%x', '~'])
def test_a_folder_name_is_never_read_as_a_setting(core, tmp_path, folder, rules):
    person, main, _side, rid = make(core, tmp_path, files={'a.txt': 'a\n'},
                                    theirs={folder + '/x.txt': 'theirs\n'})
    if rules:
        write(main, '.git/info/exclude', '.gitattributes\n')
        write(main, folder + '/.gitattributes', RULE)
        return refused(core, person, main, rid, folder + '/.gitattributes')
    tree, p = looked(core, rid)
    assert press(core, rid, body(p, tree)).json()['outcome'] == 'merged'


def test_refused_an_edited_attributes_file_that_git_tracks(core, tmp_path):
    person, main, _side, rid = _theirs_in_a_folder(core, tmp_path, attrs='# none\n')
    write(main, '.gitattributes', RULE)
    refused(core, person, main, rid, 'uncommitted changes')


@pytest.mark.parametrize('what', ['absent', 'harmless file', 'harmless untracked',
                                  'rules elsewhere'])
def test_attributes_that_cannot_change_what_is_written_do_not_refuse(core, tmp_path, what):
    person, main, _side, rid = _theirs_in_a_folder(core, tmp_path)
    if what in ('absent', 'harmless file'):
        if what == 'harmless file':
            write(tmp_path, 'own.attrs', '*.txt linguist-generated\n')
        person.git(main, 'config', 'core.attributesFile', (tmp_path / 'own.attrs').as_posix())
    elif what == 'harmless untracked':
        write(main, 'sub/.gitattributes', '*.txt linguist-generated\n')
    else:                                   # a folder the merge writes nothing into
        write(main, 'other/.gitattributes', RULE)
    tree, p = looked(core, rid)
    assert press(core, rid, body(p, tree)).json()['outcome'] == 'merged'
