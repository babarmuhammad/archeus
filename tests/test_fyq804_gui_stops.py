"""A failed import of one background-loop module must not skip the other loops
at server close (Qwen T-2453 F2)."""
import sys
from http.server import ThreadingHTTPServer

from claude_sessions import gui, gui_api


def test_a_failed_usage_import_still_stops_the_gui_api_loops(monkeypatch):
    called = []
    monkeypatch.setattr(gui_api, 'cancel_running_jobs', lambda: called.append('cancel'))
    monkeypatch.setattr(gui_api, 'stop_auto_memory_scheduler', lambda: called.append('sched'))
    monkeypatch.setitem(sys.modules, 'claude_sessions.usage', None)
    monkeypatch.setattr(ThreadingHTTPServer, 'server_close', lambda self: None)
    gui._Server.__new__(gui._Server).server_close()
    assert called == ['cancel', 'sched']
