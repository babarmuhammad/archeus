"""Worktrees of a repository where Core does not run git: said as its own state."""

import os
import subprocess

from archeus.core.homes import Homes
from archeus.core.world import worktrees


def test_off_windows_a_worktree_is_not_called_unreadable(tmp_path, monkeypatch):
    env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1')
    subprocess.run(['git', 'init', '-q', str(tmp_path)], env=env, check=True, capture_output=True)
    monkeypatch.setattr(worktrees, 'WINDOWS', False, raising=False)
    got = worktrees.listing('r', str(tmp_path), [], [], Homes())
    assert [t['state'] for t in got['trees']] == ['windows_only']
    tid = got['trees'][0]['id']
    assert worktrees.diff('r', str(tmp_path), tid, 'working', Homes())['status'] == 'windows_only'
