"""fyq1801: the worktree comparison never lets git open a path it resolved itself. Every
repository here is a throwaway one in a temporary folder."""

import hashlib
import json
import os
import subprocess
import sys
import threading
import time

import pytest

from archeus.core.homes import Homes
from archeus.core.world import worktrees
from archeus.node import local

pytestmark = pytest.mark.skipif(sys.platform != 'win32',
                                reason='Core runs git in a project repository on Windows only')

OUTSIDE = 'content from outside'
_ENV = dict({k: v for k, v in os.environ.items() if not k.startswith('GIT_')},
            GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1')
_RUN = subprocess.run


def git(cwd, *args, **kw):
    r = _RUN(['git', '-c', 'user.name=t', '-c', 'user.email=t@example.invalid',
              '-c', 'commit.gpgsign=false', *args], cwd=str(cwd), env=_ENV,
             capture_output=True, check=True, **kw)
    return r.stdout.decode('utf-8', 'replace')


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text if isinstance(text, bytes) else text.encode('utf-8'))


def repo(path, files=None, *init):
    path.mkdir(parents=True)
    git(path, 'init', '-q', '-b', 'main', *init)
    for name, text in (files or {'a.txt': 'one\ntwo\n'}).items():
        write(path / name, text)
    git(path, 'add', '-A')
    git(path, 'commit', '-qm', 'base')
    return path


def side_of(tmp_path, files=None):
    main = repo(tmp_path / 'main', files)
    git(main, 'worktree', 'add', '-qb', 'side', str(tmp_path / 'side'))
    return main, tmp_path / 'side'


def junction(link, target):
    _RUN(['cmd', '/c', 'mklink', '/J', str(link), str(target)], check=True, capture_output=True)


def tree(main, name='side'):
    return next(t for t in worktrees.listing('r', str(main), [], [], Homes())['trees']
                if t['name'] == name)


def diff(main, of='working', name='side'):
    return worktrees.diff('r', str(main), tree(main, name)['id'], of, Homes())


def said(got):
    return '\n'.join(x['text'] for x in got['lines'])


def rename_in_index(index, old, new):
    """An index name no git command would write: patched in the bytes, checksum redone."""
    data = index.read_bytes()[:-20]
    assert len(old) == len(new) and data.count(old) == 1
    data = data.replace(old, new)
    index.write_bytes(data + hashlib.sha1(data).digest())


def held(main, side, name):
    """*name* (bytes) as an index name of *side*, whatever git would think of it."""
    stand = b'P' * len(name)
    write(side / stand.decode(), 'x\n')
    git(side, 'add', stand.decode())
    rename_in_index(main / '.git' / 'worktrees' / 'side' / 'index', stand, name)
    (side / stand.decode()).unlink()


# ── N1: a name that is not UTF-8 ────────────────────────────────────────────

def test_n1_an_index_name_that_is_not_utf8_reads_nothing_outside(tmp_path):
    main, side = side_of(tmp_path)
    write(tmp_path / 'outside' / 'notes.txt', OUTSIDE + '\n')
    junction(side / 'café', tmp_path / 'outside')
    held(main, side, b'caf\xe9/notes.txt')
    got = diff(main)
    assert got['status'] == 'ok' and OUTSIDE not in json.dumps(got)
    assert 'Not compared' in said(got)


# ── N2: a tracked file replaced by a folder that names another repository ───

def test_n2_a_file_replaced_by_a_folder_with_a_git_file_shows_no_other_repository(tmp_path):
    main, side = side_of(tmp_path)
    other = repo(tmp_path / 'other', {'theirs.txt': 't\n'})
    head = git(other, 'rev-parse', 'HEAD').strip()
    (side / 'a.txt').unlink()
    (side / 'a.txt').mkdir()
    write(side / 'a.txt' / '.git', 'gitdir: %s\n' % (other / '.git').as_posix())
    got = diff(main)
    assert got['status'] == 'ok' and head[:7] not in said(got) and 'Subproject' not in said(got)


# ── N3: an empty .git beside a bare layout ──────────────────────────────────

def stderr_of_git(monkeypatch):
    seen = []

    def run(argv, *a, **kw):
        r = _RUN(argv, *a, **kw)
        seen.append(r.stderr if isinstance(r.stderr, bytes) else b'')
        return r
    monkeypatch.setattr(subprocess, 'run', run)
    return seen


@pytest.mark.parametrize('how', ['empty_git_beside_a_bare_layout', 'plain'])
def test_n3_nothing_an_include_names_is_opened(tmp_path, monkeypatch, how):
    junk = tmp_path / 'junk-include'
    write(junk, 'this is not [ a configuration\n')          # git names it if it opens it
    if how == 'plain':
        root = repo(tmp_path / 'main')
        config = root / '.git' / 'config'
    else:
        root = tmp_path / 'bare'
        git(tmp_path, 'init', '-q', '--bare', str(root))
        (root / '.git').mkdir()
        config = root / 'config'
    with open(config, 'a', encoding='utf-8') as f:
        f.write('[include]\n\tpath = %s\n' % junk.as_posix())
    seen = stderr_of_git(monkeypatch)
    assert local._project_git(str(root), ['rev-parse', '--git-dir']) is None
    assert b'junk-include' not in b''.join(seen)


# ── N4: nothing not looked at is silent ─────────────────────────────────────

def test_n4_every_folder_not_entered_is_named(tmp_path):
    main, side = side_of(tmp_path)
    write(side / 'src' / 'new_code.py', 'n\n')
    (side / 'src' / '.git').mkdir()
    write(side / 'own' / 'inner.txt', 'n\n')
    write(side / 'own' / '.git', 'gitdir: %s\n' % (main / '.git').as_posix())
    write(tmp_path / 'outside' / 'n.txt', 'n\n')
    junction(side / 'joined', tmp_path / 'outside')
    text = said(diff(main))
    for name in ('src/', 'own/', 'joined'):
        assert name in text, (name, text)
    assert 'Behind a link' in text and 'its own .git' in text


def test_n4_a_link_named_gitignore_hides_no_new_file(tmp_path):
    main, side = side_of(tmp_path)
    write(side / 'new.txt', 'n\n')
    (tmp_path / 'outside').mkdir()
    junction(side / '.gitignore', tmp_path / 'outside')
    text = said(diff(main))
    assert 'New file, not tracked yet: new.txt' in text and '.gitignore' in text


# ── N5: the configuration is not held for a whole session ───────────────────

def test_n5_another_git_config_works_during_a_session(tmp_path):
    main = repo(tmp_path / 'main')
    wrote = []

    def body(ask):
        ask(['rev-parse', 'HEAD'])
        wrote.append(_RUN(['git', 'config', 'user.probe', '1'], cwd=str(main), env=_ENV,
                          capture_output=True).returncode)
        return ask(['rev-parse', 'HEAD'])
    pair = (str(main / '.git'),) * 2
    got = local.LocalNode.tree_session(str(main), body, timeout=8,
                                       deadline=time.monotonic() + 8, expect=pair)
    assert wrote == [0] and got is not None


def test_n5_an_include_written_during_a_session_is_judged_before_the_next_process(tmp_path,
                                                                                monkeypatch):
    main = repo(tmp_path / 'main')
    write(tmp_path / 'junk-include', 'this is not [ a configuration\n')
    seen = stderr_of_git(monkeypatch)

    def body(ask):
        ask(['rev-parse', 'HEAD'])
        with open(main / '.git' / 'config', 'a', encoding='utf-8') as f:
            f.write('[include]\n\tpath = %s\n' % (tmp_path / 'junk-include').as_posix())
        return ask(['rev-parse', 'HEAD'])
    pair = (str(main / '.git'),) * 2
    assert local.LocalNode.tree_session(str(main), body, timeout=8,
                                        deadline=time.monotonic() + 8, expect=pair) is None
    assert b'junk-include' not in b''.join(seen)


# ── N6: what git itself accepts is not refused ──────────────────────────────

def _append(main, text):
    with open(main / '.git' / 'config', 'a', encoding='utf-8') as f:
        f.write(text)
    return main


def _sub_folder(main, *empty_dirs):
    sub = main / 'sub'
    sub.mkdir()
    for d in empty_dirs:
        (sub / d).mkdir(parents=True)
    return sub


def _head_and_objects(main):
    sub = _sub_folder(main, 'objects')
    write(sub / 'HEAD', 'ref: refs/heads/main\n')
    return sub


def _invalid_head(main):
    sub = _sub_folder(main, '.git/objects', '.git/refs')
    write(sub / '.git' / 'HEAD', 'nothing\n')
    return sub


def _submodule(main, tmp_path):
    inner = repo(tmp_path / 'inner')
    git(main, '-c', 'protocol.file.allow=always', 'submodule', 'add', '-q',
        inner.as_posix(), 'mod')
    return main / 'mod'


def _linked(main, tmp_path):
    git(main, 'worktree', 'add', '-qb', 'w', str(tmp_path / 'w'))
    return tmp_path / 'w'


def _bare(main, tmp_path):
    git(tmp_path, 'clone', '-q', '--bare', str(main), str(tmp_path / 'bare'))
    return tmp_path / 'bare'


def _separate(main, tmp_path):
    return repo(tmp_path / 'sep', None, '--separate-git-dir', str(tmp_path / 'sep.git'))


def _worktree_config(main, tmp_path):
    git(main, 'config', 'core.repositoryformatversion', '1')
    git(main, 'config', 'extensions.worktreeConfig', 'true')
    write(main / '.git' / 'config.worktree', '[core]\n\tbare = false\n')
    return main


LAYOUTS = {
    'comment': lambda m, t: _append(m, '# [include] is not used here\n'),
    'alias': lambda m, t: _append(m, '[alias]\n\tx = "!echo [include]"\n'),
    'branch_section': lambda m, t: _append(m, '[branch "[include"]\n\tremote = .\n'),
    'empty_include': lambda m, t: _append(m, '[include]\n'),
    'include_if_without_path': lambda m, t: _append(m, '[includeIf "gitdir:x/"]\n'),
    'big_config': lambda m, t: _append(m, '# %s\n' % ('x' * (1100 * 1024))),
    'stray_empty_git': lambda m, t: _sub_folder(m, '.git'),
    'head_and_objects': lambda m, t: _head_and_objects(m),
    'invalid_head': lambda m, t: _invalid_head(m),
    'subfolder': lambda m, t: _sub_folder(m),
    'linked_worktree': _linked,
    'submodule': _submodule,
    'bare': _bare,
    'separate_git_dir': _separate,
    'worktree_config': _worktree_config,
}


@pytest.mark.parametrize('layout', sorted(LAYOUTS))
def test_n6_the_guarded_call_answers_where_git_does(tmp_path, layout):
    main = repo(tmp_path / 'main')
    root = LAYOUTS[layout](main, tmp_path)
    ask = ['rev-parse', '--path-format=absolute', '--git-dir', '--git-common-dir']
    theirs = git(root, *ask).splitlines()
    r = local._project_git(str(root), ask)
    assert r is not None and r.returncode == 0
    assert all(map(os.path.samefile, r.stdout.splitlines(), theirs)), (r.stdout, theirs)


def test_n6_a_git_file_that_names_no_repository_is_refused(tmp_path):
    main = repo(tmp_path / 'main')
    sub = _sub_folder(main)
    write(sub / '.git', 'gitdir: %s\n' % (tmp_path / 'nothing').as_posix())
    assert local._project_git(str(sub), ['rev-parse', '--git-dir']) is None


# ── N7: a short name is not the file it aliases ─────────────────────────────

@pytest.mark.parametrize('name', [b'git~1/config', b'.git/config', b'GIT~1/config'])
def test_n7_an_index_name_never_reads_the_git_folder(tmp_path, name):
    main = repo(tmp_path / 'main')
    with open(main / '.git' / 'config', 'a', encoding='utf-8') as f:
        f.write('[probe]\n\tmark = only-in-the-git-folder\n')
    stand = b'P' * len(name)
    write(main / stand.decode(), 'x\n')
    git(main, 'add', stand.decode())
    rename_in_index(main / '.git' / 'index', stand, name)
    (main / stand.decode()).unlink()
    for of in ('working', 'staged'):
        got = diff(main, of, 'main')
        assert got['status'] == 'ok' and 'only-in-the-git-folder' not in json.dumps(got), of


# ── N8 and N9: limits and strange names have their own words ────────────────

def test_n8_a_limit_says_it_is_a_limit(tmp_path, monkeypatch):
    main, side = side_of(tmp_path)
    tid = tree(main)['id']
    monkeypatch.setattr(worktrees, 'INDEX_READ', 10)
    assert worktrees.diff('r', str(main), tid, 'working', Homes())['status'] == 'too_large'
    monkeypatch.setattr(worktrees, 'LOOK', 1)
    assert worktrees.listing('r', str(main), [], [], Homes())['status'] == 'too_large'


def test_n8_a_tracked_device_name_does_not_make_the_tree_unreadable(tmp_path):
    main = repo(tmp_path / 'main')
    blob = git(main, 'hash-object', '-w', '--stdin', input=b'x\n').strip()
    git(main, '-c', 'core.protectNTFS=false', 'update-index', '--add', '--cacheinfo',
        '100644,%s,docs/aux.md' % blob)
    write(main / 'a.txt', 'changed\n')
    got = diff(main, 'working', 'main')
    assert got['status'] == 'ok' and 'changed' in said(got)


def test_n9_a_name_with_a_lone_surrogate_is_named_as_not_compared(tmp_path):
    main, side = side_of(tmp_path)
    write(side / 'a.txt', 'changed\n')
    with open(os.path.join(str(side), 'bad\udc80name'), 'w') as f:
        f.write('n\n')
    got = diff(main)
    assert got['status'] == 'ok' and 'changed' in said(got) and 'Not compared' in said(got)
    json.dumps(got).encode('utf-8')


# ── working files are read and judged by Core alone ─────────────────────────

def status_names(root):
    return {r[3:] for r in git(root, 'status', '--porcelain', '-z', '-uno').split('\0') if r}


@pytest.mark.parametrize('autocrlf', ['true', 'false'])
def test_a_checkout_written_with_crlf_is_unchanged(tmp_path, autocrlf):
    main = repo(tmp_path / 'main')
    git(main, 'config', 'core.autocrlf', autocrlf)
    if autocrlf == 'true':
        (main / 'a.txt').unlink()
        git(main, 'checkout-index', '--index', 'a.txt')       # git writes the CRLF
    else:
        write(main / 'a.txt', 'one\r\ntwo\r\n')
    assert (main / 'a.txt').read_bytes() == b'one\r\ntwo\r\n'
    os.utime(main / 'a.txt', (1, 1))                          # so the bytes decide
    # git alone calls it modified without autocrlf; the card asks for unchanged either way
    assert status_names(main) == (set() if autocrlf == 'true' else {'a.txt'})
    # git wrote the CRLF: the index remembers that size, and nothing is said of it
    said_ = [] if autocrlf == 'true' else ['Only line endings differ: a.txt']
    assert [x['text'] for x in diff(main, 'working', 'main')['lines']] == said_
    assert tree(main, 'main')['changed'] == 0
    write(main / 'a.txt', 'one\r\nthree\r\n')
    got = diff(main, 'working', 'main')
    assert [(x['kind'], x['text']) for x in got['lines'] if x['kind'] in ('add', 'del')] == [
        ('del', 'two'), ('add', 'three')]


def test_the_changed_files_are_the_ones_git_status_names(tmp_path):
    main = repo(tmp_path / 'main', {n: n + '\n' for n in (
        'keep', 'edit', 'gone', 'staged', 'becomes_dir', 'skip', 'Case')})
    write(main / 'edit', 'other\n')
    (main / 'gone').unlink()
    write(main / 'staged', 'other\n')
    git(main, 'add', 'staged')
    (main / 'becomes_dir').unlink()
    write(main / 'becomes_dir' / 'f', 'n\n')
    git(main, 'update-index', '--skip-worktree', 'skip')
    (main / 'skip').unlink()
    os.rename(main / 'Case', main / 'case')
    write(main / 'intended', 'n\n')
    git(main, 'add', '-N', 'intended')
    os.utime(main / 'keep', (1, 1))                  # stat-dirty, same content
    theirs = status_names(main)
    assert theirs == {'edit', 'gone', 'staged', 'becomes_dir', 'intended'}
    assert tree(main, 'main')['changed'] == len(theirs)
    working = {f['name']: f['kind'] for f in diff(main, 'working', 'main')['files']
               if f['kind'] != 'untracked'}
    assert working == {'edit': 'changed', 'gone': 'deleted', 'becomes_dir': 'deleted',
                       'intended': 'new'}


def test_a_file_that_keeps_its_size_and_time_but_is_as_new_as_the_index_is_read(tmp_path):
    main = repo(tmp_path / 'main')
    stamp = os.stat(main / 'a.txt').st_mtime_ns
    write(main / 'a.txt', 'one\nTWO\n')
    os.utime(main / 'a.txt', ns=(stamp, stamp))
    os.utime(main / '.git' / 'index', ns=(stamp, stamp))
    assert tree(main, 'main')['changed'] == 1


def test_a_text_without_a_last_newline_is_drawn_line_by_line(tmp_path):
    main = repo(tmp_path / 'main', {'a.txt': 'one\ntwo'})
    write(main / 'a.txt', 'one\nthree')
    lines = [(x['kind'], x['text']) for x in diff(main, 'working', 'main')['lines']]
    assert ('del', 'two') in lines and ('add', 'three') in lines


def test_a_file_staged_as_another_type_is_one_file(tmp_path):
    main = repo(tmp_path / 'main')
    blob = git(main, 'hash-object', '-w', '--stdin', input=b'target').strip()
    git(main, 'update-index', '--cacheinfo', '120000,%s,a.txt' % blob)
    got = diff(main, 'staged', 'main')
    assert [f['name'] for f in got['files']] == ['a.txt']


def test_two_trees_that_changed_one_file_in_two_cases_overlap(tmp_path):
    main = repo(tmp_path / 'main')
    for name, spelled in (('one', 'New.txt'), ('two', 'new.txt')):
        git(main, 'worktree', 'add', '-qb', name, str(tmp_path / name))
        write(tmp_path / name / spelled, name + '\n')
        git(tmp_path / name, 'add', spelled)
    got = worktrees.listing('r', str(main), [], [], Homes())['overlaps']
    assert [o['count'] for o in got] == [1]


def test_ahead_and_behind_of_the_upstream_are_not_swapped(tmp_path):
    main = repo(tmp_path / 'main')
    git(main, 'branch', 'up')
    git(main, 'branch', '--set-upstream-to=up')
    for n in ('1', '2'):
        git(main, 'checkout', '-q', 'up')
        write(main / ('u' + n), 'x\n')
        git(main, 'add', '-A')
        git(main, 'commit', '-qm', n)
    git(main, 'checkout', '-q', 'main')
    write(main / 'm', 'x\n')
    git(main, 'add', '-A')
    git(main, 'commit', '-qm', 'm')
    got = tree(main, 'main')
    assert (got['ahead'], got['behind'], got['against']) == (1, 2, 'upstream')


def test_a_link_inside_a_worktree_record_makes_the_tree_unreadable(tmp_path):
    main, side = side_of(tmp_path)
    (tmp_path / 'outside').mkdir()
    junction(main / '.git' / 'worktrees' / 'side' / 'extra', tmp_path / 'outside')
    assert tree(main)['state'] == 'unreadable'


def test_a_worktree_whose_dot_git_is_a_folder_is_unreadable(tmp_path):
    main, side = side_of(tmp_path)
    (side / '.git').unlink()
    git(side, 'init', '-q')
    assert tree(main)['state'] == 'unreadable'


def test_an_excludes_file_the_repository_names_hides_nothing(tmp_path):
    main, side = side_of(tmp_path)
    write(tmp_path / 'excluded', 'new.txt\n')
    git(main, 'config', 'core.excludesFile', (tmp_path / 'excluded').as_posix())
    write(side / 'new.txt', 'n\n')
    assert 'New file, not tracked yet: new.txt' in said(diff(main))


def test_a_file_reached_through_a_link_is_refused_from_its_handle(tmp_path):
    # a folder swapped for a junction after it was listed: the walk cannot see it, the handle does
    from archeus.node import treeread
    write(tmp_path / 'outside' / 'notes.txt', OUTSIDE)
    (tmp_path / 'tree').mkdir()
    write(tmp_path / 'tree' / 'own.txt', 'mine')
    junction(tmp_path / 'tree' / 'sub', tmp_path / 'outside')
    root = str(tmp_path / 'tree')
    final = treeread.final_path(root)
    assert treeread.read(root, final, ('own.txt',), 100) == b'mine'
    for parts in (('sub', 'notes.txt'), ('sub',), ('own.txt::$DATA',)):
        with pytest.raises(OSError):
            treeread.read(root, final, parts, 100)


# ── review round: a folder is judged before it is listed ────────────────────

def _long(path):
    """*path* as written: no Win32 rewriting of a name, no length limit."""
    return '\\\\?\\' + str(path)


def _outside(tmp_path):
    write(tmp_path / 'outside' / 'deep' / 'payroll-OUTSIDE.xlsx', OUTSIDE)
    return tmp_path / 'outside'


def test_a_folder_whose_name_windows_rewrites_is_never_another(tmp_path):
    main, side = side_of(tmp_path)
    os.mkdir(_long(side / 'a.'))
    with open(_long(side / 'a.' / 'own.txt'), 'w') as f:
        f.write('n\n')
    junction(side / 'a', _outside(tmp_path))
    try:
        got = said(diff(main))
        assert 'OUTSIDE' not in got
        assert 'Not looked into (Windows would rewrite its name): a./' in got
        assert 'Behind a link, not looked at: a' in got
    finally:
        os.rmdir(side / 'a')                                # the link first
        os.remove(_long(side / 'a.' / 'own.txt'))
        os.rmdir(_long(side / 'a.'))


def test_a_folder_swapped_for_a_link_after_its_parent_was_listed_is_not_listed(
        tmp_path, monkeypatch):
    main, side = side_of(tmp_path)
    write(side / 'zz' / 'own.txt', 'n\n')
    outside = _outside(tmp_path)
    real = local.LocalNode.tree_session

    def session(workdir, body, **kw):
        def swapping(ask):
            def asked(args, *a, **k):
                # git is asked about the parent's names before the folder itself is listed
                if args[0] == 'check-ignore' and not (side / 'zz_gone').exists():
                    os.rename(side / 'zz', side / 'zz_gone')
                    junction(side / 'zz', outside)
                return ask(args, *a, **k)
            return body(asked)
        return real(workdir, swapping, **kw)
    monkeypatch.setattr(local.LocalNode, 'tree_session', staticmethod(session))
    try:
        got = said(diff(main))
        assert (side / 'zz_gone').exists()                  # the swap happened
        assert 'OUTSIDE' not in got
        assert 'Not looked into (it cannot be listed): zz/' in got
    finally:
        os.rmdir(side / 'zz')


def test_a_deep_file_is_read_whatever_the_long_path_setting(tmp_path, monkeypatch):
    # stands in for the Windows default: an unprefixed long path is not found
    def short_only(real):
        def call(path, *a, **k):
            if isinstance(path, str) and len(path) >= 248 and not path.startswith('\\\\?\\'):
                raise FileNotFoundError(2, 'path too long', path)
            return real(path, *a, **k)
        return call
    main, side = side_of(tmp_path)
    deep = '/'.join(['d' * 50] * 5)
    os.makedirs(_long(side / deep.replace('/', os.sep)))
    for name in ('kept.txt', 'new.txt'):
        with open(_long(side / deep.replace('/', os.sep) / name), 'wb') as f:
            f.write(b'one\n')
    git(side, '-c', 'core.longpaths=true', 'add', deep + '/kept.txt')
    git(side, '-c', 'core.longpaths=true', 'commit', '-qm', 'deep')
    with open(_long(side / deep.replace('/', os.sep) / 'kept.txt'), 'wb') as f:
        f.write(b'changed\n')
    for name in ('scandir', 'stat', 'lstat', 'mkdir'):
        monkeypatch.setattr(os, name, short_only(getattr(os, name)))
    got = diff(main)
    assert {f['name']: f['kind'] for f in got['files']} == {
        deep + '/kept.txt': 'changed', deep + '/new.txt': 'untracked'}


def test_a_folder_is_listed_no_further_than_the_limit(tmp_path, monkeypatch):
    main, side = side_of(tmp_path)
    for n in range(1500):
        (side / ('new-file-with-a-long-enough-name-%04d' % n)).write_bytes(b'')
    monkeypatch.setattr(worktrees, 'LOOK', 50)
    got = diff(main)
    assert 'Not every new file was looked for.' in said(got)
    assert len([f for f in got['files'] if f['kind'] == 'untracked']) <= 51


def test_a_tracked_file_in_a_folder_over_the_limit_is_not_deleted(tmp_path, monkeypatch):
    main = repo(tmp_path / 'main', {'f%02d' % n: 'x\n' for n in range(30)})
    monkeypatch.setattr(worktrees, 'LOOK', 5)
    monkeypatch.setattr(worktrees, '_linked_inside', lambda gitdir, common: '')   # LOOK bounds it too
    assert tree(main, 'main')['changed'] == 0


# ── somebody else's repository ──────────────────────────────────────────────

ADMINS, ME, OTHER = 'S-1-5-32-544', 'S-1-5-21-1-1001', 'S-1-5-21-1-1002'


@pytest.mark.parametrize('owner,member,mine', [
    (ME, False, True), (OTHER, True, False), (ADMINS, True, True), (ADMINS, False, False),
    (None, True, False)])
def test_who_may_own_a_repository(monkeypatch, tmp_path, owner, member, mine):
    from archeus.node import gitfiles

    def owner_sid(path):
        if owner is None:
            raise OSError('the owner cannot be read')
        return owner
    monkeypatch.setattr(gitfiles, 'owner_sid', owner_sid)
    monkeypatch.setattr(gitfiles, 'account', lambda: (ME, member))
    main = repo(tmp_path / 'main')
    if mine:
        assert gitfiles.git_dirs(str(main))
    else:
        with pytest.raises(OSError):
            gitfiles.git_dirs(str(main))


def test_the_real_owner_reader(tmp_path):
    from archeus.node import gitfiles
    assert gitfiles.owned(str(tmp_path))
    assert not gitfiles.owned(os.environ['WINDIR'])          # read only


@pytest.mark.parametrize('theirs', ['.git file', 'git directory', 'worktree root'])
def test_a_repository_of_somebody_else_is_never_given_to_git(tmp_path, monkeypatch, theirs):
    from archeus.node import gitfiles
    main, side = side_of(tmp_path)
    ran = tmp_path / 'ran'
    git(main, 'config', 'diff.external', 'sh -c "echo > %s"' % ran.as_posix())
    write(side / 'a.txt', 'changed\n')
    foreign = os.path.normcase(str({'.git file': side / '.git',
                                    'git directory': main / '.git' / 'worktrees' / 'side',
                                    'worktree root': side}[theirs]))
    real = gitfiles.owner_sid
    monkeypatch.setattr(gitfiles, 'owner_sid', lambda p: OTHER
                        if os.path.normcase(os.path.normpath(p)) == foreign else real(p))
    assert local._project_git(str(side), ['diff', 'HEAD']) is None
    assert local.LocalNode.tree_session(str(side), lambda ask: ask(['ls-files']), timeout=8,
                                        deadline=time.monotonic() + 8, expect=(
                                            str(main / '.git' / 'worktrees' / 'side'),
                                            str(main / '.git'))) is None
    assert not ran.exists()


# ── hard links, line endings, ignore files, submodules, external diffs ──────

def test_a_file_with_a_second_name_is_not_read(tmp_path):
    main, side = side_of(tmp_path)
    write(tmp_path / 'outside' / 'secret.txt', OUTSIDE)
    (side / 'a.txt').unlink()
    os.link(tmp_path / 'outside' / 'secret.txt', side / 'a.txt')
    got = diff(main)
    assert OUTSIDE not in said(got)
    assert 'Not compared (it has more than one name, a hard link): a.txt' in said(got)
    assert [f['kind'] for f in got['files']] == ['not_compared']
    assert tree(main)['changed'] == 0 and tree(main)['changed_cut']


def test_an_unchanged_looking_file_with_a_second_name_counts_as_unchanged(tmp_path):
    main, side = side_of(tmp_path)
    os.utime(side / 'a.txt', (1, 1))
    git(side, 'update-index', '--refresh')                   # the unchanged shortcut applies
    os.link(side / 'a.txt', tmp_path / 'second-name')
    assert diff(main)['lines'] == []
    got = tree(main)
    assert got['changed'] == 0 and not got['changed_cut']


def test_the_names_are_counted_on_the_handle_that_is_read(tmp_path, monkeypatch):
    from archeus.node import treeread
    main, side = side_of(tmp_path)
    write(side / 'a.txt', 'changed\n')
    opened = []
    real = treeread._open
    chosen = tree(main)['id']                                # the list reads the file too

    def counting(k, path, *a):
        if path.endswith('a.txt'):
            opened.append(path)
        return real(k, path, *a)
    monkeypatch.setattr(treeread, '_open', counting)
    got = worktrees.diff('r', str(main), chosen, 'working', Homes())
    assert 'changed' in said(got) and len(opened) == 1       # no open only to count names
    os.link(side / 'a.txt', tmp_path / 'second-name')
    del opened[:]
    got = worktrees.diff('r', str(main), chosen, 'working', Homes())
    assert 'hard link): a.txt' in said(got) and len(opened) == 1


@pytest.mark.parametrize('committed,written', [
    (b'one\ntwo\n', b'one\r\ntwo\r\n'), (b'one\r\ntwo\r\n', b'one\ntwo\n')])
def test_only_the_line_endings_differing_is_said_and_no_more(tmp_path, committed, written):
    main = repo(tmp_path / 'main')
    git(main, 'config', 'core.autocrlf', 'false')
    (main / 'a.txt').write_bytes(committed)
    git(main, 'add', '-A')
    git(main, 'commit', '-qm', 'endings', '--allow-empty')
    (main / 'a.txt').write_bytes(written)
    got = diff(main, 'working', 'main')
    assert [x['text'] for x in got['lines']] == ['Only line endings differ: a.txt']
    assert got['files'] == [] and tree(main, 'main')['changed'] == 0


def test_an_ignore_file_is_found_under_any_case(tmp_path):
    main = repo(tmp_path / 'main')
    write(main / '.Gitignore', '*.log\n')
    write(main / 'x.log', 'n\n')
    got = said(diff(main, 'working', 'main'))
    assert '.Gitignore' in got and 'x.log' not in got


def test_an_unstaged_submodule_move_does_not_read_as_clean(tmp_path):
    main = repo(tmp_path / 'main')
    mod = _submodule(main, tmp_path)
    git(main, 'commit', '-qm', 'sub')
    git(mod, 'commit', '-qm', 'moved', '--allow-empty')
    assert status_names(main) == {'mod'}
    assert tree(main, 'main')['changed_cut']
    assert 'Not compared (a submodule, whose commit is not read): mod' in said(
        diff(main, 'working', 'main'))


def test_no_comparison_runs_an_external_diff(tmp_path, monkeypatch):
    main, side = side_of(tmp_path)
    ran = tmp_path / 'ran'
    git(main, 'config', 'diff.external', 'sh -c "echo > %s"' % ran.as_posix())
    write(side / 'b.txt', 'n\n')
    git(side, 'add', 'b.txt')
    git(side, 'commit', '-qm', 'b')
    write(side / 'a.txt', 'changed\n')
    git(side, 'add', 'a.txt')
    sent = []
    real = local.LocalNode.tree_session

    def session(workdir, body, **kw):
        def recording(ask):
            def asked(args, *a, **k):
                sent.append(args)
                return ask(args, *a, **k)
            return body(asked)
        return real(workdir, recording, **kw)
    monkeypatch.setattr(local.LocalNode, 'tree_session', staticmethod(session))
    for of in ('working', 'staged', 'branch'):
        assert diff(main, of)['status'] == 'ok'
    diffs = [a for a in sent if a[0].startswith('diff')]
    assert diffs and all('--no-ext-diff' in a and '--no-textconv' in a for a in diffs)
    assert not ran.exists()


# ── second review round: a listing's size and time can be old ────────────────

def _indexed(side, name='a.txt'):
    """*name* as the unchanged shortcut takes it: older than the index, and remembered."""
    os.utime(side / name, (1, 1))
    git(side, 'update-index', '--refresh')


def test_a_file_a_writer_still_holds_open_is_not_unchanged(tmp_path):
    main, side = side_of(tmp_path)
    _indexed(side)
    with open(side / 'a.txt', 'ab') as held_open:
        held_open.write(b'written and flushed\n')
        held_open.flush()
        assert 'written and flushed' in said(diff(main))
        assert tree(main)['changed'] == 1


def test_a_file_written_through_its_second_name_is_not_unchanged(tmp_path):
    main, side = side_of(tmp_path)
    _indexed(side)
    os.link(side / 'a.txt', tmp_path / 'second-name')
    with open(tmp_path / 'second-name', 'ab') as f:
        f.write(b'through the other name\n')
    assert 'hard link): a.txt' in said(diff(main))
    assert tree(main)['changed_cut']


def test_every_unchanged_looking_file_is_asked_and_the_count_is_exact(tmp_path, monkeypatch):
    names = {'f%03d' % n: 'x\n' for n in range(600)}
    main = repo(tmp_path / 'main', names)
    for name in names:
        os.utime(main / name, (1, 1))
    git(main, 'update-index', '--refresh')
    asked = []
    real = os.lstat

    def lstat(path, *a, **k):
        if os.path.basename(str(path)) in names:
            asked.append(path)
        return real(path, *a, **k)
    monkeypatch.setattr(os, 'lstat', lstat)
    got = tree(main, 'main')
    assert got['changed'] == 0 and not got['changed_cut'] and len(asked) == 600


def test_when_the_time_runs_out_nothing_is_called_unchanged_and_no_thread_is_left(
        tmp_path, monkeypatch):
    main, side = side_of(tmp_path)
    _indexed(side)
    monkeypatch.setattr(worktrees, 'ASK_RESERVE', 1000, raising=False)   # no time to ask
    before = threading.active_count()
    got = tree(main)
    assert got['state'] == 'ok' and got['changed'] == 0 and got['changed_cut']
    assert 'some may have changed' in said(diff(main))
    assert threading.active_count() == before


def test_the_ignore_file_of_a_cut_listing_is_still_read(tmp_path, monkeypatch):
    main, side = side_of(tmp_path)
    write(side / '.gitignore', '\\!*\n')                      # ignores names that start with `!`
    for n in range(30):
        write(side / ('!%02d' % n), 'n\n')                   # these sort before `.gitignore`
    monkeypatch.setattr(worktrees, 'LOOK', 10)
    monkeypatch.setattr(worktrees, '_linked_inside', lambda gitdir, common: '')
    got = diff(main)
    assert 'Not every new file was looked for.' in said(got)
    assert [f['name'] for f in got['files'] if f['name'].startswith('!')] == []
