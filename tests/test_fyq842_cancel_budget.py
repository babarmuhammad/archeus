import os
import subprocess
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from claude_sessions import proc, ui

BUDGET = 3.0
SLACK = 0.5


class _Child:
    pid = 4242
    returncode = None

    def __init__(self):
        self.killed = 0
        self._exited = threading.Event()

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        if self._exited.wait(timeout):
            return self.returncode
        raise subprocess.TimeoutExpired('child', timeout)

    def kill(self):
        self.killed += 1
        self.returncode = -9
        self._exited.set()


def _stalled_taskkill(stall):
    def run(args, *a, timeout=None, **k):
        if timeout is None:
            stall.wait(8)
            return subprocess.CompletedProcess(args, 0)
        if not stall.wait(timeout):
            raise subprocess.TimeoutExpired(args, timeout)
        return subprocess.CompletedProcess(args, 0)
    return run


def test_cancel_returns_within_budget_when_taskkill_stalls(monkeypatch):
    stall = threading.Event()
    release = threading.Event()
    monkeypatch.setattr(proc, 'WINDOWS', True)
    monkeypatch.setattr(subprocess, 'run', _stalled_taskkill(stall))
    monkeypatch.setattr(ui.render, 'render_frame', lambda *a, **k: None)
    child = _Child()
    readers = [threading.Thread(target=release.wait, args=(30,), daemon=True) for _ in range(2)]
    for r in readers:
        r.start()
    try:
        t0 = time.monotonic()
        ui._cancel_child(child, *readers)
        elapsed = time.monotonic() - t0
    finally:
        stall.set()
        release.set()
    assert elapsed < BUDGET + SLACK, elapsed
    assert child.killed == 1


def test_posix_grace_loop_shares_the_budget(monkeypatch):
    group = 4242
    sent = []

    def killpg(pgid, sig):
        sent.append(sig)

    monkeypatch.setattr(proc, 'WINDOWS', False)
    monkeypatch.setattr(os, 'killpg', killpg, raising=False)
    child = _Child()
    child.returncode = 0
    child._exited.set()
    t0 = time.monotonic()
    proc.terminate_tree(child, group, budget=0.5)
    elapsed = time.monotonic() - t0
    assert elapsed < 0.5 + SLACK, elapsed
    assert 9 in sent


def test_timed_out_taskkill_falls_back_to_direct_kill_and_warns(monkeypatch, caplog):
    stall = threading.Event()
    monkeypatch.setattr(proc, 'WINDOWS', True)
    monkeypatch.setattr(subprocess, 'run', _stalled_taskkill(stall))
    child = _Child()
    try:
        with caplog.at_level('WARNING', logger='archeus'):
            proc.terminate_tree(child, child.pid, budget=0.2)
    finally:
        stall.set()
    assert child.killed == 1
    assert any('taskkill' in r.getMessage() for r in caplog.records), caplog.text
