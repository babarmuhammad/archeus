"""pv20-fyq1459 (P24 fix, triage-qwen-r71-1456 T-2717 F2, F6, F7, F10): the GUI claim and
the desktop listener. F2 and F6 change behaviour that test_fyq1385 pins the other way
(fail closed on an unreadable claim, evict on a malformed url), so they are strict xfail
OWNER pins here. F7 and F10 are fixed. Fakes and temp folders only: no window, no
listener, no real home.
"""
import json
import logging
import os
import sys
import threading
from unittest import mock

import pytest

from claude_sessions import gui, gui_qt

LIVE_URL = 'http://127.0.0.1:5555/?k=first-instance'


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setattr(gui, 'load_settings', lambda: {'gui_shell': 'browser'})
    monkeypatch.setattr('claude_sessions.gui_api.start_auto_memory_scheduler', lambda: None)
    os.makedirs(os.path.dirname(gui._claim_path()), exist_ok=True)
    monkeypatch.setattr(gui, '_PROBE_GAP_S', 0.0)
    monkeypatch.setattr(gui, '_CLAIM_WAIT_S', 0.0)
    return gui._claim_path()


@pytest.fixture
def qt_stubs(monkeypatch):
    for name in ('PyQt6', 'PyQt6.QtWidgets', 'PyQt6.QtWebEngineWidgets', 'PyQt6.QtGui',
                 'PyQt6.QtCore', 'PyQt6.QtWebEngineCore'):
        monkeypatch.setitem(sys.modules, name, mock.MagicMock())


class _Srv:
    server_address = ('127.0.0.1', 5555)
    shut = closed = False

    def __init__(self):
        self.stop = threading.Event()

    def serve_forever(self):
        self.stop.wait(5)

    def shutdown(self):
        self.shut = True
        self.stop.set()

    def server_close(self):
        self.closed = True


class _Interrupted(BaseException):
    pass


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: an unstatable claim with no url is kept as a live holder (pinned by fyq1385 '
    'test_holder_with_unstatable_claim_is_kept_not_taken_over). Recommend treating it as '
    'unknown: probe a recorded url, else take over after the writing window, and log why.'))
def test_owner_unstatable_claim_is_not_a_live_holder(home, monkeypatch):
    monkeypatch.setattr('claude_sessions.proc.pid_alive', lambda pid: None)
    monkeypatch.setattr(gui.os.path, 'getmtime', mock.Mock(side_effect=OSError('gone')))

    assert gui._holder_verdict({'pid': 4242}, home) != 'live'


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: a malformed claim url still evicts a live holder after two probes (pinned by '
    'fyq1385 test_non_string_claim_url_does_not_crash_run_gui). Recommend refusing to evict '
    'on a malformed url and logging it.'))
def test_owner_malformed_claim_url_does_not_evict_a_live_holder(home, monkeypatch):
    served = []
    monkeypatch.setattr(gui, '_serve_gui', lambda *a: served.append(a) or 0)
    monkeypatch.setattr('claude_sessions.proc.pid_alive', lambda pid: True)
    with open(home, 'w', encoding='utf-8') as f:
        f.write(json.dumps({'pid': 4242, 'url': 5555}))

    gui.run_gui(open_browser=False)

    assert served == []


def test_claim_unreadable_after_the_probe_is_logged_and_kept(home, monkeypatch, caplog):
    served = []
    monkeypatch.setattr(gui, '_serve_gui', lambda *a: served.append(a) or 0)
    monkeypatch.setattr('claude_sessions.proc.pid_alive', lambda pid: True)
    monkeypatch.setattr(gui, '_answers', lambda url: False)
    with open(home, 'w', encoding='utf-8') as f:
        f.write(json.dumps({'pid': 4242, 'url': LIVE_URL}))

    def garbled_during_the_probe(holder):
        with open(home, 'w', encoding='utf-8') as f:
            f.write('{not json')
        return True
    monkeypatch.setattr(gui, '_holder_gone', garbled_during_the_probe)

    with caplog.at_level(logging.WARNING):
        gui.run_gui(open_browser=False)

    assert any(r.levelno >= logging.WARNING and 'claim' in r.getMessage()
               for r in caplog.records)
    with open(home, encoding='utf-8') as f:
        assert f.read() == '{not json'
    assert [p for p in os.listdir(os.path.dirname(home)) if '.evict' in p] == []


def test_origin_failure_closes_the_listener(qt_stubs, monkeypatch):
    srv = _Srv()
    monkeypatch.setattr(gui, 'make_server', lambda *a, **k: srv)

    def no_origin(url):
        raise RuntimeError('origin')
    monkeypatch.setattr(gui_qt, '_origin', no_origin)

    with pytest.raises(RuntimeError, match='origin'):
        gui_qt.run_desktop()

    assert srv.closed is True and srv.shut is False


def test_interrupt_after_the_serve_loop_started_stops_that_loop(qt_stubs, monkeypatch):
    srv = _Srv()
    monkeypatch.setattr(gui, 'make_server', lambda *a, **k: srv)

    class StartThenInterrupt(threading.Thread):
        def start(self):
            super().start()
            raise _Interrupted()
    monkeypatch.setattr(gui_qt.threading, 'Thread', StartThenInterrupt)

    with pytest.raises(_Interrupted):
        gui_qt.run_desktop()

    assert srv.shut is True and srv.closed is True
