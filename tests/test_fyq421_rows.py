"""Triage rows of the T-2323 review fixed on pv20-fyq421, one section per row."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from archeus.core.verification import evidence
from archeus.node import local as L
from claude_sessions import render, transcript, ui


# ── T-2323-1: the cap watcher still enforces the cap when the output name cannot be stat'ed ──

def test_t2323_1_the_cap_holds_when_the_output_name_cannot_be_stat(tmp_path, monkeypatch):
    out = tmp_path / 'check.out'
    real = os.path.getsize

    def getsize(path):
        if os.path.abspath(path) == os.path.abspath(str(out)):
            raise OSError('no stat')
        return real(path)
    monkeypatch.setattr(os.path, 'getsize', getsize)
    monkeypatch.setattr(L, 'CHECK_OUTPUT_CAP', 2000)
    code = 'import sys\nwhile True:\n    sys.stdout.write("x" * 100)\n    sys.stdout.flush()'
    r = L.LocalNode.run_check(str(tmp_path), [sys.executable, '-c', code],
                              timeout=15, out_path=str(out))
    assert r['error'] and 'passed 2000 bytes' in r['error']
    assert r['truncated'] is True


# ── T-2323-2: a timestamp outside the platform's clock range does not drop the transcript ──

def test_t2323_2_a_pre_1970_stamp_shows_no_time_and_the_viewer_still_opens(tmp_path, monkeypatch):
    jsonl = tmp_path / 'session.jsonl'
    jsonl.write_text('', encoding='utf-8')
    shown = []
    monkeypatch.setattr(transcript.store, 'transcript_path', lambda *_: str(jsonl))
    monkeypatch.setattr(transcript, '_read_error', lambda _p: None)
    monkeypatch.setattr(transcript, 'iter_transcript',
                        lambda _p: [{'role': 'user', 'text': 'hi', 'ts': '0001-01-01T00:00:00Z'}])
    monkeypatch.setattr(transcript, 'load_name', lambda *_: '')
    monkeypatch.setattr('claude_sessions.stats.get_session_stats_cached', lambda _p: {})
    monkeypatch.setattr(ui, 'pager', lambda title, lines, **kw: shown.append(lines))
    transcript.view_transcript('proj', 'sid', 'name', str(tmp_path))
    assert 'You' in render.strip_ansi(shown[0][0])


# ── T-2323-3: a check whose output cannot be written reports the OS error it hit ──

def test_t2323_3_a_check_that_cannot_write_its_output_names_the_os_error(monkeypatch):
    class Node:
        def run_check(self, *_a, **_k):
            raise OSError(28, 'No space left on device')
    monkeypatch.setattr(evidence, 'argv_of', lambda command, workspace: ['tool'])
    checks = evidence.run_commands(Node(), 'ws', [('test', 'tool')], verification_id='v1',
                                   timeout_s=5, verifier_version='x')
    assert checks[0]['result'] == 'error'
    assert 'No space left on device' in checks[0]['detail']
