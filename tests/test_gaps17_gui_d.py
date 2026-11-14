"""Gap tests for the HTTP server lifecycle and desktop entry in gui.py:
make_server, _Server (slot cap, teardown, thread-start failure) and run_gui.

Servers bind 127.0.0.1 on port 0 and are closed by the code under test or in a
finally. The background loops, browser, Qt shell, Timer and Popen are faked,
so no browser or subprocess runs. The URL token is never printed.
"""
import socket
import sys
import threading
import time
import types

import pytest

from claude_sessions import config, gui, gui_api, usage


def _wait(pred, timeout=5.0):
    end = time.monotonic() + timeout
    while not pred():
        if time.monotonic() > end:
            raise AssertionError('timed out waiting for condition')
        time.sleep(0.01)


def _raise_kbi():
    raise KeyboardInterrupt


def _no_server(port=0):
    raise AssertionError('browser server must not start')


class _FakeServer:
    server_address = ('127.0.0.1', 1)

    def __init__(self):
        self.closed = 0

    def serve_forever(self):
        raise KeyboardInterrupt

    def server_close(self):
        self.closed += 1


@pytest.fixture
def loops(monkeypatch):
    calls = []
    monkeypatch.setattr(gui_api, 'start_auto_memory_scheduler', lambda: calls.append('start'))
    monkeypatch.setattr(gui_api, 'stop_auto_memory_scheduler', lambda: calls.append('stop'))
    monkeypatch.setattr(usage, 'stop_background', lambda: calls.append('usage'))
    monkeypatch.setattr(gui, 'QUIT_HOOK', None)
    return calls


def _shell(monkeypatch, shell):
    monkeypatch.setattr(gui, 'load_settings', lambda: {'gui_shell': shell})


def _qt(monkeypatch, run):
    stub = types.ModuleType('claude_sessions.gui_qt')
    stub.run_desktop = run
    monkeypatch.setitem(sys.modules, 'claude_sessions.gui_qt', stub)


def _fake_server(monkeypatch):
    made = []

    def factory(port=0):
        srv = _FakeServer()
        made.append(srv)
        return srv
    monkeypatch.setattr(gui, 'make_server', factory)
    return made


def test_make_server_loopback_ephemeral(loops):
    srv = gui.make_server(0)
    try:
        host, port = srv.server_address
        assert host == '127.0.0.1'
        assert port != 0
        assert isinstance(srv, gui._Server)
    finally:
        srv.server_close()


def test_run_gui_qt_shell_returns(monkeypatch, loops):
    _shell(monkeypatch, 'auto')
    ran = []
    _qt(monkeypatch, lambda: ran.append(1))
    monkeypatch.setattr(gui, 'make_server', _no_server)

    gui.run_gui(open_browser=False)

    assert ran == [1]
    assert loops == ['start']


def test_run_gui_qt_import_error_fallback(monkeypatch, loops, capsys):
    def missing():
        raise ImportError('no PyQt6')

    made = _fake_server(monkeypatch)
    _qt(monkeypatch, missing)

    _shell(monkeypatch, 'qt')
    gui.run_gui(open_browser=False)
    assert 'PyQt6 not installed — falling back' in capsys.readouterr().out
    assert len(made) == 1 and made[0].closed == 1

    _shell(monkeypatch, 'auto')
    gui.run_gui(open_browser=False)
    assert 'PyQt6' not in capsys.readouterr().out
    assert len(made) == 2 and made[1].closed == 1


def test_run_gui_qt_crash_logs_and_falls_back(monkeypatch, loops):
    def crash():
        raise RuntimeError('qt broke')

    logged = []
    monkeypatch.setattr(config.log, 'exception', lambda msg, *a, **k: logged.append(msg))
    made = _fake_server(monkeypatch)
    _qt(monkeypatch, crash)
    _shell(monkeypatch, 'auto')

    gui.run_gui(open_browser=False)

    assert logged == ['gui: qt shell failed']
    assert len(made) == 1


@pytest.mark.parametrize('shell', ['browser', 'edge'])
def test_run_gui_skips_qt_for_browser_shell(monkeypatch, loops, shell):
    ran = []
    _qt(monkeypatch, lambda: ran.append(1))
    made = _fake_server(monkeypatch)
    _shell(monkeypatch, shell)

    gui.run_gui(open_browser=False)

    assert ran == []
    assert len(made) == 1
    assert loops == ['start']


def test_run_gui_quit_hook_shuts_down(monkeypatch, loops):
    _shell(monkeypatch, 'browser')
    t = threading.Thread(target=gui.run_gui, kwargs={'open_browser': False}, daemon=True)
    t.start()
    try:
        _wait(lambda: gui.QUIT_HOOK is not None)
        assert gui.QUIT_HOOK() is True
        t.join(5)
        assert not t.is_alive()
    finally:
        if gui.QUIT_HOOK is not None and t.is_alive():
            gui.QUIT_HOOK()
        t.join(5)
    assert loops == ['start', 'stop', 'usage']


class _FakeTimer:
    made = []

    def __init__(self, interval, fn):
        self.interval = interval
        self.fn = fn
        self.started = False
        _FakeTimer.made.append(self)

    def start(self):
        self.started = True


def _open_fn(monkeypatch, shell, open_browser):
    """Run run_gui on a fake server and return the _open callback it timed."""
    _FakeTimer.made = []
    monkeypatch.setattr(threading, 'Timer', _FakeTimer)
    _shell(monkeypatch, shell)
    _fake_server(monkeypatch)
    gui.run_gui(open_browser=open_browser)
    return _FakeTimer.made


@pytest.mark.parametrize('shell, edge_present, use_edge', [
    ('auto', True, True),
    ('edge', True, True),
    ('auto', False, False),
    ('edge', False, False),
    ('browser', True, False),
])
def test_run_gui_open_browser_paths(monkeypatch, loops, shell, edge_present, use_edge):
    edge_path = 'EDGE-EXE'
    monkeypatch.setattr(gui, '_EDGE_PATHS', (edge_path,))
    monkeypatch.setattr(gui.os.path, 'isfile',
                        lambda p: edge_present and p == edge_path)
    popen, opened = [], []
    monkeypatch.setattr(gui.subprocess, 'Popen', lambda *a, **k: popen.append(a[0]))
    monkeypatch.setattr(gui.webbrowser, 'open', lambda url: opened.append(url))

    timers = _open_fn(monkeypatch, shell, open_browser=True)
    assert len(timers) == 1 and timers[0].started and timers[0].interval == 0.3
    timers[0].fn()

    if use_edge:
        assert popen[0][0] == edge_path
        assert popen[0][1].startswith('--app=http://127.0.0.1:')
        assert opened == []
    else:
        assert popen == []
        assert len(opened) == 1 and opened[0].startswith('http://127.0.0.1:')


def test_run_gui_no_timer_without_open_browser(monkeypatch, loops):
    assert _open_fn(monkeypatch, 'auto', open_browser=False) == []


def test_run_gui_keyboard_interrupt_tears_down(monkeypatch, loops):
    _shell(monkeypatch, 'browser')
    real = gui.make_server
    made = []

    def factory(port=0):
        srv = real(port)
        srv.serve_forever = _raise_kbi
        made.append(srv)
        return srv
    monkeypatch.setattr(gui, 'make_server', factory)

    gui.run_gui(open_browser=False)

    assert len(made) == 1
    assert made[0].socket.fileno() == -1
    assert loops == ['start', 'stop', 'usage']


def test_server_slot_cap_refuses_extra_connection(monkeypatch, loops):
    monkeypatch.setattr(gui, 'MAX_CONNECTIONS', 1)
    srv = gui.make_server(0)
    a, b = socket.socketpair()
    try:
        assert srv._slots.acquire(blocking=False)
        srv.process_request(a, ('127.0.0.1', 1))
        b.settimeout(10)
        assert b.recv(1) == b''
    finally:
        a.close()
        b.close()
        srv.server_close()


def test_server_close_logs_when_background_stop_fails(monkeypatch, loops):
    def boom():
        raise RuntimeError('stop failed')

    logged = []
    monkeypatch.setattr(gui_api, 'stop_auto_memory_scheduler', boom)
    monkeypatch.setattr(config.log, 'exception', lambda msg, *a, **k: logged.append(msg))
    srv = gui.make_server(0)

    srv.server_close()

    assert logged == ['gui: stopping background loops failed']
    assert srv.socket.fileno() == -1


@pytest.mark.xfail(strict=True, reason=(
    "gui.py:1034 takes the slot before ThreadingMixIn.process_request (socketserver.py "
    "t.start()); when Thread.start raises, process_request_thread's finally never runs "
    "and the slot stays held. Low severity; fix not in this card."))
def test_server_slot_released_when_thread_start_fails(monkeypatch, loops):
    srv = gui.make_server(0)
    a, b = socket.socketpair()

    def boom(self):
        raise RuntimeError("can't start new thread")

    monkeypatch.setattr(threading.Thread, 'start', boom)
    try:
        with pytest.raises(RuntimeError):
            srv.process_request(a, ('127.0.0.1', 1))
        held = 0
        while srv._slots.acquire(blocking=False):
            held += 1
        assert held == gui.MAX_CONNECTIONS
    finally:
        a.close()
        b.close()
        srv.server_close()
