"""Triage r59 groups G66-G69 (fyq492): red tests first.

Isolation: every test that reaches conventions or settings points ARCHEUS_HOME at a
tmp folder, and CLAUDE_CONFIG_DIR is never read because the global CLAUDE.md is passed
explicitly as a tmp cfgdir.
"""

import errno
import os
import subprocess
import threading
import time

import pytest

from claude_sessions import config as _c
from claude_sessions import connections, conventions, denygen, diskgc


def _link_dir(link, target):
    if os.name == 'nt':
        subprocess.run(['cmd', '/c', 'mklink', '/J', link, target], check=True,
                       capture_output=True)
    else:
        os.symlink(target, link, target_is_directory=True)


def test_g66_junction_under_root_is_not_walked(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    root = tmp_path / 'proj'
    outside = tmp_path / 'outside'
    root.mkdir()
    outside.mkdir()
    (root / 'a.py').write_text('x = 1\n', encoding='utf-8')
    (outside / 'b.py').write_text('y = 2\n', encoding='utf-8')
    try:
        _link_dir(str(root / 'link'), str(outside))
    except (OSError, subprocess.CalledProcessError) as e:
        pytest.skip(f'cannot create a directory link here: {e}')
    files, _ = connections._walk_source_files(str(root), 100)
    assert any(f.endswith('a.py') for f in files)
    assert not any(f.endswith('b.py') for f in files)


def test_g66_unparsed_python_file_is_logged(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    root = tmp_path / 'proj'
    root.mkdir()
    bad = root / 'bad.py'
    bad.write_text('def (:\n', encoding='utf-8')
    warnings = []

    class _Log:
        def warning(self, msg, *args):
            warnings.append(msg % args)

        def __getattr__(self, name):
            return lambda *a, **k: None

    monkeypatch.setattr(connections._c, 'log', _Log())
    connections._py_import_targets(str(root), [str(bad)])
    assert any('bad.py' in w for w in warnings)


def test_g67_dangling_link_in_pruned_dir_is_removed(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    cfg = tmp_path / 'acct'
    tree = cfg / 'file-history' / 'sess'
    tree.mkdir(parents=True)
    dead = tree / 'dead.bin'
    dead.write_bytes(b'x')
    # creating a real symlink needs Windows developer mode or admin, so the dangling
    # link is stood in for: a link whose os.stat fails with ENOENT
    gone = str(dead)
    real_islink, real_stat = os.path.islink, os.stat

    def stat_gone(p, *a, **k):
        if str(p) == gone:
            raise FileNotFoundError(errno.ENOENT, 'gone', str(p))
        return real_stat(p, *a, **k)
    monkeypatch.setattr(diskgc.os.path, 'islink', lambda p: str(p) == gone or real_islink(p))
    monkeypatch.setattr(diskgc.os, 'stat', stat_gone)
    diskgc._prune_tree(str(cfg / 'file-history'), time.time(), True, str(cfg), set())
    assert not os.path.lexists(gone)


@pytest.mark.skipif(os.name != 'nt', reason='Windows names differ only in case')
def test_g68_scan_heavy_matches_names_case_insensitively(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    proj = tmp_path / 'proj'
    (proj / 'Node_Modules').mkdir(parents=True)
    (proj / 'YARN.LOCK').write_text('x', encoding='utf-8')
    pats = dict(denygen.scan_heavy(str(proj)))
    assert 'Read(Node_Modules/**)' in pats
    assert 'Read(**/YARN.LOCK)' in pats


def test_g68_merge_deny_waits_for_settings_lock(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    proj = tmp_path / 'proj'
    proj.mkdir()
    held, release, done = threading.Event(), threading.Event(), threading.Event()

    def holder():
        with _c.SETTINGS_EDIT:
            held.set()
            release.wait(5)

    def writer():
        denygen.merge_deny(str(proj), ['Read(a/**)'])
        done.set()

    h = threading.Thread(target=holder)
    h.start()
    assert held.wait(5)
    w = threading.Thread(target=writer, daemon=True)
    w.start()
    assert not done.wait(0.3)
    release.set()
    h.join(5)
    assert done.wait(5)


def test_g69_sync_to_global_holds_lock_across_read_and_write(tmp_path, monkeypatch):
    from claude_sessions import claude_md
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    cfg = tmp_path / 'acct'
    cfg.mkdir()
    monkeypatch.setattr(conventions, 'build_block', lambda: '- use pytest')
    real_span = claude_md.block_span
    blocked, started = [], []

    def span_with_second_writer(text, start, end):
        if not started:
            started.append(True)
            t = threading.Thread(target=conventions.sync_to_global, args=(str(cfg),))
            t.start()
            t.join(0.3)
            blocked.append(t.is_alive())
        return real_span(text, start, end)

    monkeypatch.setattr(claude_md, 'block_span', span_with_second_writer)
    assert conventions.sync_to_global(str(cfg)) is True
    assert blocked == [True]
