"""fyq1801: the worktree comparison never lets git open a path it resolved itself. Every
repository here is a throwaway one in a temporary folder."""

import os
import subprocess
import sys
import time

import pytest

from archeus.node import local

pytestmark = pytest.mark.skipif(sys.platform != 'win32',
                                reason='Core runs git in a project repository on Windows only')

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
