"""project_board deadline (T-2442 F3, F4): OWNER pins, strict xfail until the owner decides.

BOARD_DEADLINE_S is meant to cap the whole board. Today it caps only the wait on the
per-repo futures: the session scan and repo discovery run before the pool, and a repo
still running at the deadline keeps running after the board has returned.
"""
import time

import pytest

from claude_sessions import connections, repos, worktrees


@pytest.fixture
def stubbed(monkeypatch, tmp_path):
    monkeypatch.setattr(worktrees, 'BOARD_DEADLINE_S', 0.2)
    monkeypatch.setattr(connections, '_discover_repos', lambda root, folder: [str(tmp_path / 'a')])
    monkeypatch.setattr(repos, 'classify', lambda p: 'repo')
    return tmp_path


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="OWNER T-2442 F3: the deadline does not cover the session scan")
def test_slow_session_scan_is_bounded_by_the_board_deadline(stubbed, monkeypatch):
    def slow_scan(root, folder):
        time.sleep(1.0)
        return {}
    monkeypatch.setattr(worktrees, '_sessions_by_cwd', slow_scan)
    t0 = time.monotonic()
    worktrees.project_board(str(stubbed))
    assert time.monotonic() - t0 < 0.8


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="OWNER T-2442 F4: cancel_futures stops queued work, not running work")
def test_repo_still_running_at_the_deadline_is_finished_before_return(stubbed, monkeypatch):
    finished = []

    def slow_board(path, folder=None, by_cwd=None):
        time.sleep(1.0)
        finished.append(path)
        return {'worktrees': [], 'repo': True}
    monkeypatch.setattr(worktrees, '_sessions_by_cwd', lambda root, folder: {})
    monkeypatch.setattr(worktrees, 'board', slow_board)
    worktrees.project_board(str(stubbed))
    assert finished, 'the repo worker must not outlive the board'
