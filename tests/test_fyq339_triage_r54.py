"""Triage r54 fixes on the archeus worktree (fyq339): one section per row.

Seams: fake locks, fake sockets (socket.socketpair, no network), fake clocks
(monkeypatched time functions). Nothing here depends on Windows or POSIX
specifics; the platform branches are faked where they matter.
"""

import os
import socket
import socketserver
import sys
import threading
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import gui


# ── row 2: accept loop must not wait on a connection slot ──

def test_accept_loop_returns_at_once_when_every_slot_is_busy(monkeypatch):
    srv = gui.make_server(0)
    try:
        for _ in range(gui.MAX_CONNECTIONS):
            assert srv._slots.acquire(blocking=False)
        served = []
        monkeypatch.setattr(socketserver.ThreadingMixIn, 'process_request',
                            lambda self, req, addr: served.append(req))
        a, b = socket.socketpair()
        try:
            t0 = time.monotonic()
            srv.process_request(a, ('127.0.0.1', 1))
            assert time.monotonic() - t0 < 1
        finally:
            a.close()
            b.close()
        assert served == []
    finally:
        srv.server_close()


def test_queued_connection_is_served_once_a_slot_frees(monkeypatch):
    srv = gui.make_server(0)
    try:
        for _ in range(gui.MAX_CONNECTIONS):
            srv._slots.acquire(blocking=False)
        served = threading.Event()
        monkeypatch.setattr(socketserver.ThreadingMixIn, 'process_request',
                            lambda self, req, addr: served.set())
        a, b = socket.socketpair()
        try:
            srv.process_request(a, ('127.0.0.1', 1))
            srv._slots.release()
            assert served.wait(3)
        finally:
            a.close()
            b.close()
    finally:
        for _ in range(gui.MAX_CONNECTIONS - 1):
            srv._slots.release()
        srv.server_close()


# ── row 7: dashboard cache recomputes once, not once per poll ──

def _dash_fake(monkeypatch, started, release, calls):
    from claude_sessions import gui_api

    monkeypatch.setattr(gui_api, '_dash_cache', None)
    monkeypatch.setattr(gui_api, '_dash_cached_at', 0.0)

    def fake_compute():
        calls.append(1)
        started.set()
        release.wait(5)
        gui_api._dash_cache = {'n': len(calls)}
        gui_api._dash_cached_at = time.monotonic()
        return gui_api._dash_cache

    monkeypatch.setattr(gui_api, '_compute_dashboard', fake_compute)
    return gui_api


def test_concurrent_dashboard_polls_compute_the_payload_once(monkeypatch):
    started, release, calls = threading.Event(), threading.Event(), []
    gui_api = _dash_fake(monkeypatch, started, release, calls)
    out = []
    first = threading.Thread(target=lambda: out.append(gui_api.api_dashboard({}, None)))
    second = threading.Thread(target=lambda: out.append(gui_api.api_dashboard({}, None)))
    first.start()
    assert started.wait(3)
    second.start()
    time.sleep(0.1)
    release.set()
    first.join(5)
    second.join(5)
    assert calls == [1]
    assert out == [{'n': 1}, {'n': 1}]


def test_a_poll_during_a_refresh_gets_the_previous_payload_at_once(monkeypatch):
    started, release, calls = threading.Event(), threading.Event(), []
    gui_api = _dash_fake(monkeypatch, started, release, calls)
    monkeypatch.setattr(gui_api, '_dash_cache', {'old': 1})
    t = threading.Thread(target=gui_api.api_dashboard, args=({}, None))
    t.start()
    try:
        assert started.wait(3)
        t0 = time.monotonic()
        assert gui_api.api_dashboard({}, None) == {'old': 1}
        assert time.monotonic() - t0 < 1
        assert calls == [1]
    finally:
        release.set()
        t.join(5)


# ── row 8: a stuck log lock is bounded, and the record is skipped ──

def test_lock_file_gives_up_after_its_deadline_on_posix(monkeypatch, tmp_path):
    import types
    from claude_sessions import term

    def busy(fd, how):
        raise BlockingIOError(11, 'held')

    fake_fcntl = types.SimpleNamespace(LOCK_EX=2, LOCK_NB=4, flock=busy)
    monkeypatch.setitem(sys.modules, 'fcntl', fake_fcntl)
    monkeypatch.setattr(term, 'WINDOWS', False)
    monkeypatch.setattr(term, 'LOCK_WAIT', 0.2)
    with open(tmp_path / 'x.lock', 'a+b') as f:
        t0 = time.monotonic()
        assert term.lock_file(f) is False
        assert time.monotonic() - t0 < 2


def test_lock_file_gives_up_after_its_deadline_on_windows(monkeypatch, tmp_path):
    from claude_sessions import term

    class FakeMsvcrt:
        LK_NBLCK = 2

        @staticmethod
        def locking(fd, mode, n):
            raise OSError(36, 'busy')

    monkeypatch.setattr(term, 'WINDOWS', True)
    monkeypatch.setattr(term, 'msvcrt', FakeMsvcrt, raising=False)
    monkeypatch.setattr(term, 'LOCK_WAIT', 0.2)
    with open(tmp_path / 'x.lock', 'a+b') as f:
        t0 = time.monotonic()
        assert term.lock_file(f) is False
        assert time.monotonic() - t0 < 2


def test_record_is_skipped_not_written_unlocked_when_the_lock_is_stuck(monkeypatch, tmp_path):
    from claude_sessions import events, term

    target = tmp_path / 'events.jsonl'
    monkeypatch.setattr(events, 'path', lambda: str(target))
    monkeypatch.setattr(term, 'lock_file', lambda f: False)
    assert events.record('test-src', 'lock stuck, skip the append') is False
    assert not target.exists() or target.read_text(encoding='utf-8') == ''


# ── row 9: two snapshot writers in one second keep both index entries ──

def test_two_snapshots_in_the_same_second_keep_two_versions_and_two_entries(monkeypatch, tmp_path):
    from claude_sessions import diffview

    snap = str(tmp_path / 'snap')
    monkeypatch.setattr(diffview, '_candidate_dirs', lambda pp, pf: [snap])
    monkeypatch.setattr(diffview.time, 'time', lambda: 1000.0)
    real_read = diffview._read_index

    def slow_read(d, quarantine=True):
        time.sleep(0.1)            # widen the check-then-act window
        return real_read(d, quarantine)

    monkeypatch.setattr(diffview, '_read_index', slow_read)
    threads = [threading.Thread(target=diffview.record,
                                args=('', '', 'k.txt', 'old %d' % i, 'new %d' % i))
               for i in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(10)
    entries = [e for e in real_read(snap) if e.get('key') == 'k.txt']
    assert len(entries) == 2
    assert len({e['ts'] for e in entries}) == 2
    assert len(diffview._version_files(snap, 'k.txt')) == 2


# ── row 10: a failed Qt window setup closes the server it started ──

def test_a_failed_qt_setup_shuts_the_server_down(monkeypatch):
    from unittest import mock
    from claude_sessions import gui_qt

    class FakeServer:
        server_address = ('127.0.0.1', 9)
        shut = closed = False

        def serve_forever(self):
            pass

        def shutdown(self):
            self.shut = True

        def server_close(self):
            self.closed = True

    srv = FakeServer()
    for name in ('PySide6', 'PySide6.QtWidgets', 'PySide6.QtWebEngineWidgets',
                 'PySide6.QtGui', 'PySide6.QtCore'):
        monkeypatch.setitem(sys.modules, name, mock.MagicMock())
    sys.modules['PySide6.QtWidgets'].QApplication = mock.MagicMock(
        side_effect=RuntimeError('no display'))
    monkeypatch.setattr(gui_qt, '_icon_path', lambda: None, raising=False)
    from claude_sessions import gui
    monkeypatch.setattr(gui, 'make_server', lambda *a, **kw: srv)

    with pytest.raises(RuntimeError):
        gui_qt.run_desktop()
    assert srv.shut and srv.closed


# ── row 4: a second disk gc while one runs is refused ──

def test_a_second_disk_gc_is_refused_while_the_first_is_running(monkeypatch):
    from claude_sessions import diskgc, gui_api
    started, release = threading.Event(), threading.Event()
    calls = []

    def slow_run(**kw):
        calls.append(kw)
        started.set()
        release.wait(5)
        return {'applied': False}

    monkeypatch.setattr(diskgc, 'run', slow_run)
    first = threading.Thread(target=gui_api.call,
                             args=(gui_api.api_disk_gc, {}, {'days': 1}))
    first.start()
    try:
        assert started.wait(3)
        with pytest.raises(gui_api.Conflict) as refused:
            gui_api.call(gui_api.api_disk_gc, {}, {'days': 1})
        assert 'already running' in refused.value.body['error']
        assert len(calls) == 1
    finally:
        release.set()
        first.join(5)
    gui_api.call(gui_api.api_disk_gc, {}, {'days': 1})
    assert len(calls) == 2
