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
