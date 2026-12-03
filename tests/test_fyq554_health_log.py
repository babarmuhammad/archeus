"""fyq554: a session-log write that fails must be reported, not returned silently."""
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import config as cfg
from claude_sessions import health
from claude_sessions import store
from claude_sessions import sessions


def test_failed_session_log_write_is_logged_and_returns_false(monkeypatch, tmp_path, caplog):
    monkeypatch.setattr(health, 'SESSION_LOG', os.path.join('.archeus', 'session-log.md'))
    proj = tmp_path / 'proj'
    proj.mkdir()
    jsonl = tmp_path / 'sid.jsonl'
    jsonl.write_text('{}\n', encoding='utf-8')
    monkeypatch.setattr(store, 'transcript_path', lambda folder, sid: str(jsonl))
    monkeypatch.setattr(sessions, 'get_session_info', lambda p: ('goal', 1))
    monkeypatch.setattr(sessions, 'session_changed_files', lambda p: [])
    monkeypatch.setattr(cfg, 'write_atomic', lambda path, text, mode=None: False)
    with caplog.at_level(logging.ERROR):
        assert health.append_session_log(str(proj), str(tmp_path), 'abcdef1234567890') is False
    assert any('health: session log failed' in r.getMessage() for r in caplog.records), caplog.records
