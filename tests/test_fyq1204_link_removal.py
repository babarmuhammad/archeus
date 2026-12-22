"""A worktree holding a junction or symlink is removed; the link is removed as a link (fyq1204, Q73).

The owner chose: before git removes the worktree, each link entry inside it is removed
as a link (os.rmdir for a junction or directory link, os.unlink for a file link), never
followed. The folder the link points to, and its files, must survive. Links are made
inside tmp_path only; the directory link case needs symlink privilege and is skipped
without it.
"""
import os
import subprocess

import pytest

from archeus.node.local import LocalNode
from claude_sessions import worktrees

if os.name == 'nt':    # no such module elsewhere; its users are WINDOWS_ONLY
    import _winapi

WINDOWS_ONLY = pytest.mark.skipif(os.name != 'nt', reason='directory junctions are Windows only')


def _git(cwd, *args):
    subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@t', *args], cwd=cwd,
                   check=True, capture_output=True)


def _repo_with_worktree(tmp_path):
    repo = tmp_path / 'repo'
    repo.mkdir()
    _git(repo, 'init', '-q')
    _git(repo, 'commit', '-q', '--allow-empty', '-m', 'init')
    wt = tmp_path / 'wt'
    _git(repo, 'worktree', 'add', '-q', '-b', 'wt', str(wt))
    return repo, wt


def _outside(tmp_path):
    outside = tmp_path / 'outside'
    outside.mkdir()
    (outside / 'keep.txt').write_text('keep')
    return outside


@WINDOWS_ONLY
def test_remove_deletes_a_worktree_holding_a_junction_and_keeps_the_target(tmp_path):
    repo, wt = _repo_with_worktree(tmp_path)
    outside = _outside(tmp_path)
    try:
        _winapi.CreateJunction(str(outside), str(wt / 'link'))
    except OSError:
        pytest.skip('cannot create a directory junction here')
    ok, _ = worktrees.remove(str(wt), force=True)
    assert ok is True and not wt.exists()
    assert (outside / 'keep.txt').read_text() == 'keep'


@WINDOWS_ONLY
def test_drop_checkout_deletes_a_worktree_holding_a_junction_and_keeps_the_target(tmp_path):
    repo, wt = _repo_with_worktree(tmp_path)
    outside = _outside(tmp_path)
    try:
        _winapi.CreateJunction(str(outside), str(wt / 'link'))
    except OSError:
        pytest.skip('cannot create a directory junction here')
    assert LocalNode.drop_checkout(str(repo), str(wt)) is True
    assert not wt.exists()
    assert (outside / 'keep.txt').read_text() == 'keep'


def test_remove_deletes_a_worktree_holding_a_directory_symlink_and_keeps_the_target(tmp_path):
    repo, wt = _repo_with_worktree(tmp_path)
    outside = _outside(tmp_path)
    try:
        os.symlink(str(outside), str(wt / 'link'), target_is_directory=True)
    except OSError:
        pytest.skip('no symlink privilege here')
    ok, _ = worktrees.remove(str(wt), force=True)
    assert ok is True and not wt.exists()
    assert (outside / 'keep.txt').read_text() == 'keep'


@WINDOWS_ONLY
def test_refused_removal_of_a_dirty_worktree_keeps_its_junction(tmp_path):
    repo, wt = _repo_with_worktree(tmp_path)
    outside = _outside(tmp_path)
    try:
        _winapi.CreateJunction(str(outside), str(wt / 'link'))
    except OSError:
        pytest.skip('cannot create a directory junction here')
    (wt / 'new.txt').write_text('work')
    ok, _ = worktrees.remove(str(wt))
    assert ok is False and wt.exists() and (wt / 'new.txt').exists()
    assert os.path.lexists(wt / 'link')
    assert (outside / 'keep.txt').read_text() == 'keep'
