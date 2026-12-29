"""fyq374: file_lock reclaims a claim only when its holder is gone, and a holder
releases only the claim it wrote (branch pv20-fyq374)."""

import os
import subprocess
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import proc


def _claim(path, text, age):
    path.write_text(text, encoding='utf-8')
    old = time.time() - age
    os.utime(path, (old, old))


def _dead_pid():
    child = subprocess.Popen([sys.executable, '-c', 'pass'])
    child.wait()
    return child.pid


def test_stale_claim_of_a_live_pid_is_not_stolen(tmp_path):
    lock = tmp_path / 'sync.lock'
    _claim(lock, '%d %.3f' % (os.getpid(), time.time() - 100), age=100)
    with pytest.raises(TimeoutError):
        with proc.file_lock(str(lock), wait=0.2, stale=30.0):
            pass
    assert lock.exists()


def test_stale_claim_of_a_dead_pid_is_reclaimed(tmp_path):
    lock = tmp_path / 'sync.lock'
    _claim(lock, '%d %.3f' % (_dead_pid(), time.time() - 100), age=100)
    with proc.file_lock(str(lock), wait=0.2, stale=30.0):
        assert lock.exists()
    assert not lock.exists()


def test_holder_never_removes_a_successor_claim(tmp_path):
    lock = tmp_path / 'sync.lock'
    successor = '%d %.3f successor' % (os.getpid() + 1, time.time())
    with proc.file_lock(str(lock), wait=0.2, stale=30.0):
        lock.write_text(successor, encoding='utf-8')
    assert lock.read_text(encoding='utf-8') == successor
