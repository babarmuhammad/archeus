"""fyq564: the injected transcript file is created owner-only (mode 0600)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import context_inject, sessions, stats, store, transcript


def test_injected_transcript_is_created_with_mode_0600(tmp_path, monkeypatch):
    monkeypatch.setattr(transcript, 'iter_transcript', lambda p: [{'role': 'user', 'text': 'hi'}])
    monkeypatch.setattr(stats, 'get_session_stats_cached', lambda p: {})
    monkeypatch.setattr(sessions, 'load_name', lambda f, s: 'name')
    monkeypatch.setattr(store, 'transcript_path', lambda f, s: str(tmp_path / 'x.jsonl'))
    monkeypatch.setattr(context_inject, '_prune', lambda *a: None)
    seen = {}

    def spy(path, text, mode=None, errors='strict'):
        seen['mode'] = mode
        return True

    monkeypatch.setattr(context_inject, 'write_atomic', spy)
    context_inject._write_context_file(str(tmp_path), 'folder', 'sid', 'acct')
    assert seen['mode'] == 0o600
