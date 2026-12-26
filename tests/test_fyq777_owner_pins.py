"""OWNER pins (T-fyq777 triage): each test states the behaviour the review asks for and is
xfail(strict=True). The pinned tests named in each reason still assert the current behaviour;
a strict xfail flips to a failure once the owner rules and the fix lands."""

import pytest

from claude_sessions import sessions, testfilter_hook, transcripts, worklog


@pytest.mark.xfail(strict=True, reason='OWNER: testfilter_hook _RUNNERS skips python3 -m pytest; '
                   'pinned by tests/test_gaps18_testfilter_hook_a.py::test_runner_regex_python3_not_matched')
def test_python3_pytest_is_a_filtered_runner():
    assert testfilter_hook._RUNNERS.search('python3 -m pytest -q')


@pytest.mark.xfail(strict=True, reason='OWNER: session_files(limit=0) returns every file, '
                   'pinned by tests/test_gaps6_claude_sessions_transcripts.py (limit=0 line)')
def test_session_files_limit_zero_returns_nothing(tmp_path):
    for n in ('a.jsonl', 'b.jsonl'):
        (tmp_path / n).write_text('{}\n')
    assert transcripts.session_files(str(tmp_path), limit=0) == []


@pytest.mark.xfail(strict=True, reason='OWNER: capture_session fails open when get_session_stats raises '
                   '(the headless gate is skipped); a stats miss is ruled to keep the episode')
def test_a_headless_capture_is_not_saved_when_its_stats_raise(monkeypatch, tmp_path):
    saved = []
    monkeypatch.setattr(worklog, 'summarize_transcript', lambda tp, pp: ('work', ['f.py'], {}))
    monkeypatch.setattr(worklog, 'add_entry', lambda pp, e: saved.append(e) or [])

    def boom(tp):
        raise RuntimeError('stats parse failed')
    monkeypatch.setattr(sessions, 'get_session_stats', boom)
    assert worklog.capture_session(str(tmp_path), 's1', str(tmp_path / 't.jsonl')) is None
    assert saved == []
