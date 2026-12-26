"""Triage r54 fixes on the archeus worktree (fyq343): one section per row.

Seams: fake callables replace the file scans and the header reads; the
system-prompt and style files live under tmp_path.
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import pi


# ── row 1: pi.projects when a session file vanishes between two scans ──

def test_projects_skips_a_directory_whose_session_file_vanished(monkeypatch):
    calls = {'n': 0}

    def fake_files(d):
        calls['n'] += 1
        return [(1.0, 'a.jsonl')] if calls['n'] == 1 else []

    monkeypatch.setattr(pi, '_dirs', lambda home: ['d1'])
    monkeypatch.setattr(pi, '_files', fake_files)
    monkeypatch.setattr(pi, 'header', lambda p: {'cwd': '/work/proj'})
    assert pi.projects('home') == []


# ── row 2: memory unit corpus reads at most PER_FILE_CHARS from a file ──

class _SpyFile:
    def __init__(self, text):
        self.text = text
        self.sizes = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, n=-1):
        self.sizes.append(n)
        return self.text[:n] if n >= 0 else self.text


def test_unit_corpus_reads_only_the_capped_prefix_of_a_huge_file(monkeypatch, tmp_path):
    from claude_sessions import memory
    spy = _SpyFile('x' * (memory.PER_FILE_CHARS * 1000))
    monkeypatch.setattr(memory, 'open', lambda *a, **k: spy, raising=False)
    corpus = memory._unit_corpus(str(tmp_path), [str(tmp_path / 'big.md')])
    assert spy.sizes and all(0 < n <= memory.PER_FILE_CHARS for n in spy.sizes)
    assert len(corpus) < memory.PER_FILE_CHARS + 100


# ── row 3: statusline graph cache keeps a bounded number of projects ──

def test_statusline_graph_cache_is_bounded_across_many_projects(monkeypatch, tmp_path):
    from claude_sessions import memory, statusline
    monkeypatch.setattr(memory, 'load_memory', lambda p, *a, **k: {'entities': []})
    monkeypatch.setattr(statusline, '_graph_cache', {})
    for i in range(100):
        graph = tmp_path / f'p{i}' / memory.MEM_SUBDIR / memory.GRAPH_NAME
        graph.parent.mkdir(parents=True)
        graph.write_text('{}', encoding='utf-8')
        statusline._load(str(tmp_path / f'p{i}'))
    assert len(statusline._graph_cache) <= 64


# ── row 4: session stats cache keeps a bounded number of files ──

def test_session_stats_cache_is_bounded_across_many_sessions(monkeypatch, tmp_path):
    from claude_sessions import sessions
    monkeypatch.setattr(sessions, '_info_cache', {})
    monkeypatch.setattr(sessions, '_disk_cache_hit', lambda p, k: (False, None))
    monkeypatch.setattr(sessions, '_disk_cache_store', lambda *a: None)
    monkeypatch.setattr(sessions._t, 'iter_json', lambda p: iter(()))
    for i in range(300):
        f = tmp_path / f's{i}.jsonl'
        f.write_text('', encoding='utf-8')
        sessions._parse_session(str(f))
    assert len(sessions._info_cache) <= 256


# ── row 5: forget_pass takes the project's scan lock before it writes ──

def test_forget_pass_refuses_while_another_thread_holds_the_scan_lock(tmp_path):
    import threading
    from claude_sessions import memory
    proj = str(tmp_path)
    assert memory.acquire_scan_lock(proj) is True
    refused = []

    def run():
        try:
            memory.forget_pass(proj)
        except memory.MemoryBusy as e:
            refused.append(e)

    t = threading.Thread(target=run)
    t.start()
    t.join()
    memory.clear_scan_lock(proj)
    assert refused


# ── row 6: notify-send is spawned by the path the lookup resolved ──

def test_notify_send_is_spawned_by_its_resolved_path(monkeypatch):
    import shutil
    from claude_sessions import notify, proc
    monkeypatch.setattr(proc, 'WINDOWS', False)
    monkeypatch.setattr(notify.sys, 'platform', 'linux')
    monkeypatch.setattr(shutil, 'which',
                        lambda name: '/usr/bin/notify-send' if name == 'notify-send' else None)
    argv = notify.command('title', 'message')
    assert argv[0] == '/usr/bin/notify-send'
