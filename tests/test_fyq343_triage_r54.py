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
