"""Triage r54 fixes on the archeus worktree (fyq340): one section per row.

Seams: the confined walk's os.scandir and os.lstat are replaced by fakes that raise
FileNotFoundError for an entry the workload removed; nothing runs outside tmp_path.
"""

import os
import sys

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
