"""OWNER pin: board() reports 'unavailable' for a path that is not a repo (T-2442 F6).

worktrees.board() returns {'repo': 'unavailable'} whenever list_worktrees() is empty,
and the comment there calls that a state separate from 'not a repo'. The code cannot
tell the two apart, and tests/test_plugins_worktrees.py:242 pins 'unavailable' for a
non-repo. Recommendation: return False for a path git does not recognise as a repo
and keep 'unavailable' only for a repo that git failed to list, then update that pin."""

import pytest

from claude_sessions import worktrees


@pytest.mark.xfail(strict=True, reason="OWNER: non-repo and unreadable repo share the 'unavailable' sentinel")
def test_not_a_repo_is_not_reported_as_unavailable(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'cfg'))
    assert worktrees.board(str(tmp_path / 'not-a-repo'), by_cwd={})['repo'] is False
