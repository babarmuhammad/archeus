"""Worktree removal must never delete through a junction or symlink (fyq1134, P24 R1-R3).

Git follows a junction when it removes a worktree, so a `--force` removal deleted the
files of the folder the junction points to. The junction cases need `mklink /J`, which
needs no admin rights, so they run on Windows only.
"""
import os
import subprocess

import pytest

from archeus.node import local
from archeus.node.local import LocalNode
from claude_sessions import worktrees

WINDOWS_ONLY = pytest.mark.skipif(os.name != 'nt', reason='directory junctions are Windows only')


def _git(cwd, *args):
    subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@t', *args], cwd=cwd,
                   check=True, capture_output=True)


def _repo_with_worktree(tmp_path, name='wt'):
    repo = tmp_path / 'repo'
    repo.mkdir()
    _git(repo, 'init', '-q')
    _git(repo, 'commit', '-q', '--allow-empty', '-m', 'init')
    wt = tmp_path / name
    _git(repo, 'worktree', 'add', '-q', '-b', name, str(wt))
    return repo, wt


def _junction(link, target):
    target.mkdir()
    (target / 'keep.txt').write_text('keep')
    made = subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(target)],
                          capture_output=True)
    if made.returncode != 0:
        pytest.skip('cannot create a directory junction here')


@WINDOWS_ONLY
def test_forced_remove_refuses_a_junction_inside_the_worktree(tmp_path):
    repo, wt = _repo_with_worktree(tmp_path)
    outside = tmp_path / 'outside'
    _junction(wt / 'link', outside)
    ok, msg = worktrees.remove(str(wt), force=True)
    assert ok is False and 'junction' in msg
    assert (outside / 'keep.txt').exists() and wt.exists()


@WINDOWS_ONLY
def test_remove_refuses_a_junction_that_names_a_clean_linked_worktree(tmp_path):
    repo, wt = _repo_with_worktree(tmp_path)
    alias = tmp_path / 'alias'
    made = subprocess.run(['cmd', '/c', 'mklink', '/J', str(alias), str(wt)], capture_output=True)
    if made.returncode != 0:
        pytest.skip('cannot create a directory junction here')
    ok, _ = worktrees.remove(str(alias))
    assert ok is False
    assert wt.exists()


@WINDOWS_ONLY
def test_node_remove_refuses_a_junction_inside_the_worktree(tmp_path):
    repo, wt = _repo_with_worktree(tmp_path)
    outside = tmp_path / 'outside'
    _junction(wt / 'link', outside)
    assert LocalNode.remove_worktree(str(repo), str(wt), discard=True) is False
    assert (outside / 'keep.txt').exists() and wt.exists()


def test_clean_worktree_is_removed(tmp_path):
    repo, wt = _repo_with_worktree(tmp_path)
    ok, msg = worktrees.remove(str(wt))
    assert (ok, msg) == (True, 'Removed wt')
    assert not wt.exists()


def test_dirty_worktree_is_refused_without_force(tmp_path):
    repo, wt = _repo_with_worktree(tmp_path)
    (wt / 'new.txt').write_text('work')
    ok, _ = worktrees.remove(str(wt))
    assert ok is False and (wt / 'new.txt').exists()


def test_node_remove_clean_worktree_is_removed(tmp_path):
    repo, wt = _repo_with_worktree(tmp_path)
    assert LocalNode.remove_worktree(str(repo), str(wt)) is True
    assert not wt.exists()


def test_node_remove_keeps_uncommitted_work_unless_discard(tmp_path):
    repo, wt = _repo_with_worktree(tmp_path)
    (wt / 'new.txt').write_text('work')
    assert LocalNode.remove_worktree(str(repo), str(wt)) is False
    assert (wt / 'new.txt').exists()
    assert LocalNode.remove_worktree(str(repo), str(wt), discard=True) is True
    assert not wt.exists()


def test_node_remove_never_takes_the_main_tree(tmp_path):
    repo, _ = _repo_with_worktree(tmp_path)
    assert LocalNode.remove_worktree(str(repo), str(repo)) is False
    assert (repo / '.git').exists()


def test_base_checkout_validates_the_path_before_dropping(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(local, 'GIT_DIR_MAX', 10)
    monkeypatch.setattr(LocalNode, 'drop_checkout', lambda root, path: calls.append(path))
    with pytest.raises(local.PathTooLong):
        LocalNode.base_checkout(str(tmp_path), str(tmp_path / 'wt'), 'HEAD')
    assert calls == []


def test_link_refusal_passes_a_plain_folder(tmp_path):
    folder = tmp_path / 'plain'
    (folder / 'sub').mkdir(parents=True)
    (folder / 'sub' / 'f.txt').write_text('x')
    assert worktrees.link_refusal(str(folder)) is None
    assert worktrees.link_refusal(str(tmp_path / 'missing')) is None


