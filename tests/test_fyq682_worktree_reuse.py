"""fyq682: an existing worktree directory is reused only when it is a worktree of
this repository with the expected branch checked out (Codex design-automation1 #1).

OWNER: both reuse paths are pinned unchecked by tests that forbid git from running
on an existing directory (test_gaps25_node_local_a.py:287 for add_worktree,
test_node_local_staging_gaps.py TestWorktreesAndMerge::
test_a_worktree_dir_that_is_already_there_is_taken_as_ours_without_asking_git for
mission_worktree). Until the owner flips those pins, the wrong-branch and
foreign-repository reuse below are strict xfail. Without the check a switched mission
worktree receives a verified task's merge in the wrong branch (verification/worker.py)."""
import os

import pytest

from archeus.node.local import LocalNode
from v1.integration.test_long_paths import _git, _plain_repo, git_env  # noqa: F401

OWNER = ('OWNER: mission_worktree/add_worktree reuse is pinned unchecked by '
         'tests/v1/unit/test_node_local_staging_gaps.py::TestWorktreesAndMerge::'
         'test_a_worktree_dir_that_is_already_there_is_taken_as_ours_without_asking_git '
         'and tests/v1/unit/test_gaps25_node_local_a.py:287')


@pytest.mark.xfail(strict=True, reason=OWNER)
def test_mission_worktree_refuses_a_directory_switched_to_another_branch(git_env, tmp_path):
    repo = _plain_repo(tmp_path)
    _git(repo, 'branch', 'archeus/m')
    _git(repo, 'branch', 'other')
    path = str(tmp_path / 'mission')
    LocalNode.mission_worktree(repo, path, 'archeus/m', 'main')
    _git(path, 'checkout', '-q', 'other')

    with pytest.raises(OSError):
        LocalNode.mission_worktree(repo, path, 'archeus/m', 'main')


@pytest.mark.xfail(strict=True, reason=OWNER)
def test_mission_worktree_refuses_a_directory_of_another_repository(git_env, tmp_path):
    repo = _plain_repo(tmp_path)
    _git(repo, 'branch', 'archeus/m')
    foreign = str(tmp_path / 'foreign')
    os.makedirs(foreign)
    _git(foreign, 'init', '-q', '-b', 'main')
    _git(foreign, 'commit', '-q', '--allow-empty', '-m', 'base')
    _git(foreign, 'branch', 'archeus/m')
    path = str(tmp_path / 'mission')
    _git(foreign, 'worktree', 'add', '-q', path, 'archeus/m')

    with pytest.raises(OSError):
        LocalNode.mission_worktree(repo, path, 'archeus/m', 'main')


@pytest.mark.xfail(strict=True, reason=OWNER)
def test_add_worktree_refuses_a_directory_switched_to_another_branch(git_env, tmp_path):
    repo = _plain_repo(tmp_path)
    _git(repo, 'branch', 'archeus/m')
    _git(repo, 'branch', 'other')
    path = str(tmp_path / 'task')
    LocalNode.add_worktree(repo, path, 'archeus/m', base='main')
    _git(path, 'checkout', '-q', 'other')

    with pytest.raises(OSError):
        LocalNode.add_worktree(repo, path, 'archeus/m', base='main')
