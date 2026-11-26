"""Triage r54 fixes on the archeus worktree (fyq340): one section per row.

Seams: the confined walk's os.scandir and os.lstat are replaced by fakes that raise
FileNotFoundError for an entry the workload removed; nothing runs outside tmp_path.
"""

import os
import subprocess
import sys
import threading
import time
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from archeus.node import isolation as iso


# ── T-9050 row 4: an entry deleted during the confined walk is skipped ──

class _Vanished:
    """A directory entry whose file was removed after the listing was read."""

    def __init__(self, e):
        self.name, self.path = e.name, e.path

    def stat(self, follow_symlinks=True):
        raise FileNotFoundError('removed by the workload (synthetic)')


def test_an_entry_deleted_during_the_walk_is_skipped_not_accounting_failed(tmp_path, monkeypatch):
    root = tmp_path / 'scratch'
    root.mkdir()
    (root / 'kept').write_bytes(b'z' * 300)
    (root / 'gone').write_bytes(b'z' * 5000)
    real = os.scandir

    class Listing:
        def __init__(self, path):
            self._it = real(path)

        def __enter__(self):
            return [_Vanished(e) if e.name == 'gone' else e for e in self._it.__enter__()]

        def __exit__(self, *exc):
            return self._it.__exit__(*exc)
    monkeypatch.setattr(os, 'scandir', Listing)
    assert iso._tree_bytes([str(root)]) == 300


def test_a_queued_directory_removed_before_its_turn_is_skipped(tmp_path, monkeypatch):
    root = tmp_path / 'scratch'
    (root / 'sub').mkdir(parents=True)
    (root / 'kept').write_bytes(b'z' * 300)
    real, target = os.lstat, os.path.normcase(os.path.abspath(root / 'sub'))

    def lstat(p, *a, **kw):
        if os.path.normcase(os.path.abspath(p)) == target:
            raise FileNotFoundError('removed by the workload (synthetic)')
        return real(p, *a, **kw)
    monkeypatch.setattr(os, 'lstat', lstat)
    assert iso._tree_bytes([str(root)]) == 300


# ── T-9050 row 6: a refused listener connection is drained before it is closed ──

class _FakeConn:
    def getsockname(self):
        return ('127.0.0.1', 1)

    def getpeername(self):
        return ('127.0.0.1', 2)


def test_a_refused_listener_connection_is_drained_before_close(monkeypatch):
    from archeus.node import broker_listener as BL
    order = []
    monkeypatch.setattr(BL.wire, '_drain', lambda sock: order.append('drain'))
    monkeypatch.setattr(BL, '_close', lambda sock: order.append('close'))
    backend = SimpleNamespace(attest=lambda ctx: 'evidence', release=lambda ctx, ev: None)
    listener = BL._Listener(None, 0, backend, None, None)
    listener._admit = lambda ctx, evidence: (None, 'origin_user')
    listener._refused = lambda why: order.append('refused')
    listener.handle(_FakeConn())
    assert order == ['refused', 'drain', 'close']


# ── T-9050 row 7: the run_check cap watcher and the child's life ──

class _Child:
    """A child that runs until it is killed; its output file is left as the test made it."""

    def __init__(self, argv, cwd=None, env=None, stdout=None, **kw):
        self.returncode = None
        self.pid = 4343
        self.killed = threading.Event()

    def poll(self):
        return -9 if self.killed.is_set() else None

    def wait(self, timeout=None):
        if not self.killed.wait(timeout):
            raise subprocess.TimeoutExpired('child', timeout)
        return -9


def test_a_getsize_error_in_the_cap_watcher_stops_the_child_as_over_the_cap(tmp_path, monkeypatch):
    from archeus.node import local as L
    killed, real, calls = [], os.path.getsize, []

    def kill_tree(child):
        killed.append(child)
        child.killed.set()

    def getsize(p):
        calls.append(p)
        if len(calls) == 1:
            raise OSError('unreadable (synthetic)')
        return real(p)
    monkeypatch.setattr(L.proc, 'kill_tree', kill_tree)
    monkeypatch.setattr(subprocess, 'Popen', _Child)
    monkeypatch.setattr(os.path, 'getsize', getsize)
    t0 = time.monotonic()
    r = L.LocalNode.run_check(str(tmp_path), ['tool'], timeout=30, out_path=str(tmp_path / 'o'))
    assert time.monotonic() - t0 < 10, 'the watcher died and the child ran to the timeout'
    assert len(killed) == 1
    assert r['error'] and r['error'].startswith('output passed')


def test_a_child_that_cannot_be_watched_is_killed_when_the_watcher_fails_to_start(tmp_path,
                                                                                  monkeypatch):
    from archeus.node import local as L
    killed = []

    def kill_tree(child):
        killed.append(child)
        child.killed.set()

    def no_thread(*a, **kw):
        raise RuntimeError('cannot start a thread (synthetic)')
    monkeypatch.setattr(L.proc, 'kill_tree', kill_tree)
    monkeypatch.setattr(subprocess, 'Popen', _Child)
    monkeypatch.setattr(L.threading.Thread, 'start', no_thread)
    with pytest.raises(RuntimeError):
        L.LocalNode.run_check(str(tmp_path), ['tool'], timeout=30, out_path=str(tmp_path / 'o'))
    assert len(killed) == 1


# ── T-9050 row 10: removing an isolation record removes its lock file too ──

def test_removing_an_isolation_record_removes_its_lock_file(tmp_path, monkeypatch):
    from archeus.node import isolation as I
    rec = tmp_path / 'e1.json'
    rec.write_text('{}', encoding='utf-8')
    monkeypatch.setattr(I, 'isolation_state', lambda eid: str(rec))
    monkeypatch.setattr(I, '_stored_record', lambda path, eid, api: {'gen': 'g1'})
    I.Isolation._remove_record(SimpleNamespace(boundary=None), 'e1', 'g1')
    assert not rec.exists()
    assert not (tmp_path / 'e1.json.lock').exists()


# ── T-9052 row 3: a pinned stage whose destination exists is a StageError ──

def test_a_pinned_stage_onto_an_existing_destination_raises_stage_error(tmp_path):
    from archeus.node import staging as S
    dest = tmp_path / 'sdk'
    dest.mkdir()
    with pytest.raises(S.StageError, match='exists'):
        S._stage_pinned(str(tmp_path), str(dest), {}, lambda root, pins=None: None)


# ── T-9052 row 4: a policy file is deleted even when its handle will not close ──

def test_a_policy_file_is_deleted_even_when_its_handle_refuses_to_close():
    from archeus.node import win32_mxc as W
    api = W.Win32Api.__new__(W.Win32Api)
    calls = []

    def close_handle(handle):
        if handle == 'file':
            raise W.Win32Error('CloseHandle', 6)
    api.close_handle = close_handle
    api._call = lambda name, *args: calls.append((name, args))
    with pytest.raises(W.Win32Error):
        api.remove_policy('policy.bin', W.PolicyLease('file', []))
    assert ('DeleteFileW', ('policy.bin',)) in calls


# ── T-9052 row 9: a seeded copy is flushed to disk before it is read back ──

def test_a_seed_copy_is_fsynced_before_it_is_read_back(tmp_path, monkeypatch):
    from archeus.node import seed as SD
    src, dst = tmp_path / 'src.bin', tmp_path / 'dst.bin'
    src.write_bytes(b'z' * 100)
    order = []
    real_fsync, real_sha = os.fsync, SD._sha
    monkeypatch.setattr(os, 'fsync', lambda fd: order.append('fsync') or real_fsync(fd))
    monkeypatch.setattr(SD, '_sha', lambda p: order.append('sha') or real_sha(p))
    SD._copy(str(src), str(dst), 'src.bin')
    assert order == ['fsync', 'sha']
