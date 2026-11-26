"""Triage r54 fixes on the archeus worktree (fyq340): one section per row.

Seams: the confined walk's os.scandir and os.lstat are replaced by fakes that raise
FileNotFoundError for an entry the workload removed; nothing runs outside tmp_path.
"""

import os
import sys
from types import SimpleNamespace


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
