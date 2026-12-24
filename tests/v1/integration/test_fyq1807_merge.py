"""Inventory row 47, last piece: a worktree's committed head merged into the branch of the
repository's main worktree, from any `admin` device. Real temporary repositories only."""

import os
import subprocess
import sys

import pytest

from archeus.api import auth
from archeus.core.domain import ids
from archeus.core.world import merge, worktrees
from archeus.node.local import LocalNode

from v1.integration.test_execution_http import _post
from v1.integration.test_fyq1803_add_folder import TUNNEL, _paired, core as remote  # noqa: F401
from v1.integration.test_sessions_http import core  # noqa: F401

pytestmark = pytest.mark.skipif(sys.platform != 'win32',
                                reason='Core runs git in a project repository on Windows only')


@pytest.fixture(autouse=True)
def unhurried(monkeypatch):
    """A loaded test machine must not turn a preview into "time limit reached": the limit has
    its own test."""
    monkeypatch.setattr(merge, 'SECONDS', 120)


class Person:
    """The person's own git: their global configuration, which Core's git never reads."""

    def __init__(self, base, config=''):
        self.config = base / 'person.gitconfig'
        self.config.write_text(config)

    def git(self, cwd, *args, check=True):
        env = dict(os.environ, GIT_CONFIG_GLOBAL=str(self.config), GIT_CONFIG_NOSYSTEM='1')
        r = subprocess.run(['git', '-c', 'user.name=p', '-c', 'user.email=p@example.invalid',
                            '-c', 'commit.gpgsign=false', *args], cwd=str(cwd), env=env,
                           capture_output=True, stdin=subprocess.DEVNULL, check=check)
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
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob('*')
            if p.is_file() and '.git' not in p.relative_to(root).parts}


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
    # no pairing grants `admin` today (auth.PAIR_SCOPES): the test widens the code's grant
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


def test_refused_line_endings_set_only_in_the_persons_own_settings(core, tmp_path):
    person, main, _side, rid = make(core, tmp_path, config=CRLF)
    assert (main / 'a.txt').read_bytes() == b'one\r\ntwo\r\n'
    for f in ('a.txt', 'b.txt'):            # a stat git trusts must not hide it
        os.utime(main / f, (1000, 1000))
    person.git(main, 'update-index', '-q', '--refresh')
    refused(core, person, main, rid, 'core.autocrlf')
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


def _foresaw_nothing(monkeypatch):
    """The preview misses a conflict, as when something moves under it."""
    real = merge._foreseen
    monkeypatch.setattr(merge, '_foreseen', lambda path, into_head, head: (
        real(path, into_head, into_head)))


def test_a_conflict_met_by_the_merge_itself_is_rolled_back(core, tmp_path, monkeypatch):
    person, main, _side, rid = _clashing(core, tmp_path)
    before = files_of(main), person.head(main)
    _foresaw_nothing(monkeypatch)
    tree, p = looked(core, rid)
    r = press(core, rid, body(p, tree)).json()
    assert (r['outcome'], r['files']) == ('conflict', ['a.txt']), r
    assert (files_of(main), person.head(main)) == before
    assert person.status(main) == '' and not events(core)


@pytest.mark.parametrize('broken', ['--abort', 'merge', 'head'])
def test_what_cannot_be_confirmed_is_said_so(core, tmp_path, monkeypatch, broken):
    from archeus.node import local
    if broken == '--abort':
        person, main, _side, rid = _clashing(core, tmp_path)
        _foresaw_nothing(monkeypatch)
    else:
        person, main, _side, rid = make(core, tmp_path)
    tree, p = looked(core, rid)
    real = local._project_git

    def fails(root, args, *a, **k):
        if broken == '--abort' and '--abort' in args:
            return None
        if broken == 'merge' and 'merge' in args and '--no-ff' in args:
            return None                      # a timeout answers so
        return real(root, args, *a, **k)
    monkeypatch.setattr(local, '_project_git', fails)
    if broken == 'head':
        monkeypatch.setattr(LocalNode, 'git_head', staticmethod(lambda w: None))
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
    from archeus.node import local
    person, main, _side, rid = make(core, tmp_path)
    person.git(main, 'branch', 'other')
    other = tmp_path / 'other'
    person.git(main, 'worktree', 'add', '-q', str(other), 'other')
    commit(person, other, {'o.txt': 'o\n'})
    tree, p = looked(core, rid)
    real = local._project_git

    def theirs_first(root, args, *a, **k):
        if 'merge' in args and '--no-ff' in args:
            person.git(main, 'merge', '-q', '--no-ff', '--no-commit', 'other')
        return real(root, args, *a, **k)
    monkeypatch.setattr(local, '_project_git', theirs_first)
    r = press(core, rid, body(p, tree))
    assert r.status == 200 and r.json()['outcome'] == 'unconfirmed', r.json()
    assert (main / '.git' / 'MERGE_HEAD').read_text().strip() == person.head(other)
    assert (main / 'o.txt').exists() and not events(core)


def test_the_guarded_merge_leaves_an_open_merge_in_a_persons_checkout(tmp_path):
    person = Person(tmp_path)
    main = tmp_path / 'r'
    main.mkdir()
    person.git(main, 'init', '-q', '-b', 'main')
    commit(person, main, {'a.txt': 'a\n'})
    person.git(main, 'checkout', '-q', '-b', 'other')
    commit(person, main, {'o.txt': 'o\n'})
    rev = person.head(main)
    person.git(main, 'checkout', '-q', 'main')
    person.git(main, 'merge', '-q', '--no-ff', '--no-commit', 'other')
    with pytest.raises(OSError):
        LocalNode.git_merge(str(main), rev, 'm', into='main')
    assert (main / '.git' / 'MERGE_HEAD').exists() and (main / 'o.txt').exists()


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
