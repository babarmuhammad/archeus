"""fyq380 (triage r55 T-2316): a failed claim write leaves no claim, a denied lock
directory on POSIX is not reported as contention, and skipped status lines are
described as still checked for automation paths."""

import logging
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from archeus.core.execution import origin
from claude_sessions import proc


def test_a_failed_claim_write_leaves_no_claim(monkeypatch, tmp_path):
    lock = tmp_path / 'sync.lock'

    def broken_fdopen(fd, mode):
        os.close(fd)
        raise OSError('disk full')
    monkeypatch.setattr(proc.os, 'fdopen', broken_fdopen)
    with pytest.raises(OSError, match='disk full'):
        with proc.file_lock(str(lock), wait=0.2, stale=30.0):
            pass
    assert not lock.exists()


def test_a_denied_lock_dir_on_posix_raises_permission_error(monkeypatch, tmp_path):
    monkeypatch.setattr(proc, 'WINDOWS', False)

    def denied(path, flags, mode=0o777):
        raise PermissionError(13, 'denied', path)
    monkeypatch.setattr(proc.os, 'open', denied)
    with pytest.raises(PermissionError):
        with proc.file_lock(str(tmp_path / 'sync.lock'), wait=0.2, stale=30.0):
            pass


def test_a_permission_error_on_windows_still_waits_as_contention(monkeypatch, tmp_path):
    monkeypatch.setattr(proc, 'WINDOWS', True)

    def busy(path, flags, mode=0o777):
        raise PermissionError(13, 'busy', path)
    monkeypatch.setattr(proc.os, 'open', busy)
    with pytest.raises(TimeoutError):
        with proc.file_lock(str(tmp_path / 'sync.lock'), wait=0.2, stale=30.0):
            pass


def test_skipped_status_lines_are_still_checked_for_automation(caplog):
    with caplog.at_level(logging.WARNING, logger='archeus.execution'):
        got = origin.classify(['! .git/config', 'M a.py'], seeded=5)
    assert got['automation_touched'] == ['.git/config']
    assert got['origin'] == {'repo': 4, 'agent_added': 0, 'agent_modified': 1, 'agent_deleted': 0}
    assert 'still checked for automation paths' in caplog.text
