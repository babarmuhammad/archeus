"""P24 fyq1002: a transcript that is the session's own file under a different letter case is
not reported as still there after a delete (finding 7: Windows paths compare case-insensitively).
The case fold is monkeypatched so the test runs the same on any file system."""

import os

from claude_sessions import session_menu


def test_a_transcript_differing_only_in_case_from_own_is_not_reported(tmp_path, monkeypatch):
    folder = tmp_path / 'proj'
    folder.mkdir()
    transcript = folder / 'ABC.jsonl'
    transcript.write_text('{}\n', encoding='utf-8')
    same_file = str(transcript)
    real_exists = os.path.exists
    monkeypatch.setattr(session_menu.store, 'transcript_path', lambda f, sid: same_file)
    monkeypatch.setattr(os.path, 'normcase', lambda p: p.lower())
    # after the delete a case-insensitive file system still answers for the removed file
    monkeypatch.setattr(os.path, 'exists', lambda p: p == same_file or real_exists(p))
    assert session_menu._delete_session(str(folder), 'abc') == []


def test_a_different_transcript_is_still_reported_under_the_case_fold(tmp_path, monkeypatch):
    folder = tmp_path / 'proj'
    folder.mkdir()
    other = str(tmp_path / 'elsewhere' / 'ABC.jsonl')
    real_exists = os.path.exists
    monkeypatch.setattr(session_menu.store, 'transcript_path', lambda f, sid: other)
    monkeypatch.setattr(os.path, 'normcase', lambda p: p.lower())
    monkeypatch.setattr(os.path, 'exists', lambda p: p == other or real_exists(p))
    assert session_menu._delete_session(str(folder), 'abc') == ['ABC.jsonl: transcript still there']
