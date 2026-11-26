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
