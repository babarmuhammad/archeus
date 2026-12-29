"""Round 55 triage rows built on pv20-fyq388: one section per row.

Seams: monkeypatched os/glob/webbrowser calls, in-memory text streams, and
symlinks or junctions where the platform allows them. No network, no real jobs.
"""

import io
import json
import os
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import (codex, connections, conventions, ctxaudit,  # noqa: E402
                             diskgc, harnesses, memory, migrate, proc, review, statusline)


def _link_dir(target, link):
    """A symlink, or on Windows a junction (needs no privilege); False if neither works."""
    try:
        os.symlink(target, link, target_is_directory=True)
        return True
    except OSError:
        if os.name != 'nt':
            return False
    return subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(target)],
                          capture_output=True).returncode == 0


# ── 9091-2: bytes are counted only for files that were really removed ──

def test_9091_2_prune_counts_only_files_it_removed(tmp_path, monkeypatch):
    old = tmp_path / 'old.jsonl'
    old.write_bytes(b'x' * 10)
    cutoff = time.time() + 3600
    assert diskgc._prune_tree(str(tmp_path), cutoff, False, str(tmp_path), set()) == (10, 1)

    def refuse(path):
        raise PermissionError(path)
    monkeypatch.setattr(diskgc.os, 'remove', refuse)
    assert diskgc._prune_tree(str(tmp_path), cutoff, True, str(tmp_path), set()) == (0, 0)
    assert old.exists()


# ── 9091-9: the extended-length prefix is matched whatever its case ──

def test_9091_9_real_cwd_strips_a_lowercase_device_prefix():
    assert codex.real_cwd('\\\\?\\unc\\srv\\share\\p') == '\\\\srv\\share\\p'
    assert codex.real_cwd('\\\\?\\c:\\proj') == 'c:\\proj'


# ── 9091-4: the graph opens through a percent-encoded file URI ──

def test_9091_4_open_graph_encodes_the_path_in_the_uri(tmp_path, monkeypatch):
    graph = tmp_path / 'proj#1' / 'graph.html'
    graph.parent.mkdir()
    graph.write_text('x', encoding='utf-8')
    monkeypatch.delattr(connections.os, 'startfile', raising=False)
    opened = []
    monkeypatch.setattr(webbrowser, 'open', lambda url: opened.append(url) or True)
    assert connections.open_graph(str(graph)) == (True, '')
    assert len(opened) == 1 and '%231' in opened[0] and '#' not in opened[0]


# ── 9091-6: fence lines take the file's own line ending ──

def test_9091_6_protect_section_keeps_crlf_line_endings(tmp_path):
    md = tmp_path / 'CLAUDE.md'
    md.write_bytes(b'# Top\r\n\r\n## Rules\r\nkeep this line\r\n')
    assert ctxaudit.protect_section(str(md), 'keep this line') is True
    raw = md.read_bytes()
    assert raw.count(b'\n') == raw.count(b'\r\n')


# ── 9091-7: an undecodable global CLAUDE.md is logged, not dropped silently ──

def test_9091_7_undecodable_global_claude_md_is_logged(tmp_path, monkeypatch):
    from claude_sessions import config
    path = tmp_path / 'CLAUDE.md'
    path.write_bytes('caf\xe9 \u2014 notes\n'.encode('cp1252'))
    monkeypatch.setattr(config, 'global_claude_md_for', lambda cfgdir=None: str(path))
    monkeypatch.setattr(conventions, 'build_block', lambda: 'block')
    warned = []
    monkeypatch.setattr(conventions._c.log, 'warning', lambda *a, **k: warned.append(a))
    assert conventions.sync_to_global(str(tmp_path)) is False
    assert warned


# ── 9092-8: a dangling candidate does not break the harness exe lookup ──

def test_9092_8_exe_skips_a_dangling_candidate(tmp_path, monkeypatch):
    import glob
    good = tmp_path / 'tool-new.exe'
    good.write_text('x', encoding='utf-8')
    dangling = tmp_path / 'tool-old.exe'     # matched by the glob, target absent
    monkeypatch.setattr(glob, 'glob', lambda pat: [str(good), str(dangling)])
    monkeypatch.setattr(harnesses, 'descriptor',
                        lambda hid=None: {'exe_names': ['tool'], 'exe_globs': ['%s.exe']})
    assert harnesses.exe('claude') == str(good)


# ── 9096-1: the review command prints UTF-8 even into a piped stdout ──

def test_9096_1_review_cli_switches_stdout_to_utf8(tmp_path, monkeypatch):
    (tmp_path / '.git').mkdir()
    out = io.TextIOWrapper(io.BytesIO(), encoding='cp1252')
    monkeypatch.setattr(sys, 'stdout', out)
    monkeypatch.setattr(review, 'run_review', lambda *a, **k: None)
    monkeypatch.setattr(review, 'render_lines', lambda result: ['\u25cf finding'])
    assert review.review_cli([str(tmp_path)]) == 0
    assert out.encoding.lower().replace('-', '') == 'utf8'


# ── 9094-3: a live lock with a future stamp is not reclaimed as stale ──

def test_9094_3_future_stamp_of_a_live_owner_is_not_stale(tmp_path):
    project = tmp_path / 'proj'
    project.mkdir()
    lock = memory._scan_lock_path(str(project))
    os.makedirs(os.path.dirname(lock), exist_ok=True)
    with open(lock, 'w', encoding='utf-8') as f:
        json.dump({'pid': os.getpid(), 'updated': time.time() + 3600}, f)
    assert memory._read_scan_lock(str(project)) is not None


# ── 9094-10: a symlinked source is moved as a link, never descended into ──

def test_9094_10_merge_does_not_move_the_contents_of_a_linked_source(tmp_path):
    target = tmp_path / 'real'
    target.mkdir()
    (target / 'a.txt').write_text('a', encoding='utf-8')
    src = tmp_path / 'old'
    if not _link_dir(target, src):
        pytest.skip('no symlink or junction support')
    dst = tmp_path / 'new'
    dst.mkdir()
    moved, failed = [], []
    migrate._move(str(src), str(dst), moved, failed)
    assert (target / 'a.txt').exists()
    assert moved == []


# ── 9096-6: the pythonw swap ignores the case of the extension ──

def test_9096_6_interpreter_swap_ignores_extension_case(tmp_path, monkeypatch):
    exe = tmp_path / 'Python.EXE'
    exe.write_text('x', encoding='utf-8')
    w = tmp_path / 'pythonw.exe'
    w.write_text('x', encoding='utf-8')
    monkeypatch.setattr(statusline.os, 'name', 'nt')
    monkeypatch.setattr(sys, 'executable', str(exe))
    assert statusline._interpreter() == str(w)


# ── T-2319 F1: an orphan HEAD (unborn branch) reviews the working tree ──

def test_t2319_f1_orphan_head_with_other_branches_reviews_everything(monkeypatch):
    def git(args, cwd, timeout=15, max_bytes=None):
        if args[0] == 'symbolic-ref':
            return 'refs/heads/orphan\n'
        if args[0] == 'for-each-ref':
            return '' if 'refs/heads/orphan' in args else 'refs/heads/main'
        if args[0] == 'mktree':
            return '4b825dc642cb6eb9a060e54bf8d69288fbee4904\n'
        return None
    calls = []
    monkeypatch.setattr(proc, 'git', git)
    monkeypatch.setattr(review, '_diff', lambda project, args: calls.append(args) or 'DIFF')
    assert review.get_diff('/repo') == 'DIFF'
    assert calls == [['diff', '4b825dc642cb6eb9a060e54bf8d69288fbee4904']]


# ── T-2319 F10: a failed stat keeps the cached graph for the next render ──

def test_t2319_f10_stat_failure_keeps_the_cached_graph(tmp_path, monkeypatch):
    from claude_sessions import memory, statusline
    proj = str(tmp_path)
    graph = os.path.join(proj, memory.MEM_SUBDIR, memory.GRAPH_NAME)
    os.makedirs(os.path.dirname(graph))
    Path(graph).write_text('{}', encoding='utf-8')
    calls = []
    monkeypatch.setattr(memory, 'load_memory', lambda p, *a: calls.append(p) or {'n': len(calls)})
    statusline._graph_cache.pop(proj, None)
    statusline._load(proj)
    real_stat = os.stat

    def flaky(path, *a, **k):
        if str(path) == graph:
            raise OSError('stat failed')
        return real_stat(path, *a, **k)
    monkeypatch.setattr(statusline.os, 'stat', flaky)
    statusline._load(proj)
    monkeypatch.setattr(statusline.os, 'stat', real_stat)
    before = len(calls)
    statusline._load(proj)
    assert len(calls) == before


# ── T-2319 F4: a busy lock names a dropped event on stderr at most once a minute ──

def test_t2319_f4_busy_lock_writes_at_most_one_stderr_line(tmp_path, monkeypatch, capsys):
    from contextlib import contextmanager
    from claude_sessions import events
    monkeypatch.setattr(events, 'path', lambda: str(tmp_path / 'events.jsonl'))
    monkeypatch.setattr(events, '_busy_warned_at', 0.0)

    @contextmanager
    def busy(p):
        yield False
    monkeypatch.setattr(events, '_exclusive', busy)
    for name in ('alpha', 'bravo', 'charlie', 'delta', 'echo'):
        assert events.record(name, 'failure in ' + name) is False
    assert capsys.readouterr().err.count('\n') <= 1
