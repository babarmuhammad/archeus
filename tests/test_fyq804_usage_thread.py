"""A usage refresh that cannot start a thread leaves a log line, not a silent
'pending' (Qwen T-2490 F3)."""
import logging
import threading

from claude_sessions import gui_api


def test_a_refresh_thread_that_cannot_start_is_logged(monkeypatch, caplog):
    def no_thread(*a, **k):
        raise RuntimeError("can't start new thread")
    monkeypatch.setattr(threading, 'Thread', no_thread)
    with caplog.at_level(logging.WARNING):
        gui_api._start_usage_refresh(object())
    assert any('usage refresh' in r.getMessage() for r in caplog.records)
