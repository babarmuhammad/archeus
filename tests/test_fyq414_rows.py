"""Audit row T-3061 (card 71-6): proxy_base.Server caps its handler threads and never makes the accept thread wait."""

import http.server
import socket
import threading
import time

import pytest

from claude_sessions import config, proxy_base


class _Ok(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header('Content-Length', '0')
        self.end_headers()


class _Boom(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        raise RuntimeError('handler failed')


@pytest.fixture(autouse=True)
def _no_request_log(monkeypatch):
    monkeypatch.setattr(config, 'log_request_error', lambda *a, **k: None)


def _server(monkeypatch, handler, cap=1):
    monkeypatch.setattr(proxy_base, 'MAX_CONNECTIONS', cap)
    return proxy_base.make_server(0, handler, 'test')


def test_connection_over_the_cap_is_refused_without_waiting(monkeypatch):
    srv = _server(monkeypatch, _Ok)
    a, b = socket.socketpair()
    try:
        assert srv._slots.acquire(blocking=False)
        started = time.monotonic()
        srv.process_request(a, ('127.0.0.1', 1))
        assert time.monotonic() - started < 1
        b.settimeout(5)
        assert b.recv(1) == b''
    finally:
        a.close()
        b.close()
        srv.server_close()


def test_slot_comes_back_after_a_request(monkeypatch):
    srv = _server(monkeypatch, _Ok)
    a, b = socket.socketpair()
    try:
        assert srv._slots.acquire(blocking=False)
        b.sendall(b'GET / HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n')
        srv.process_request_thread(a, ('127.0.0.1', 1))
        b.settimeout(5)
        assert b'200 OK' in b.recv(1024)
        assert srv._slots.acquire(blocking=False)
    finally:
        a.close()
        b.close()
        srv.server_close()


def test_slot_comes_back_after_a_failing_handler(monkeypatch):
    srv = _server(monkeypatch, _Boom)
    a, b = socket.socketpair()
    try:
        assert srv._slots.acquire(blocking=False)
        b.sendall(b'GET / HTTP/1.1\r\nHost: x\r\n\r\n')
        srv.process_request_thread(a, ('127.0.0.1', 1))
        assert srv._slots.acquire(blocking=False)
    finally:
        a.close()
        b.close()
        srv.server_close()


def test_slot_comes_back_when_the_handler_thread_cannot_start(monkeypatch):
    srv = _server(monkeypatch, _Ok)
    a, b = socket.socketpair()

    def cannot_start(self):
        raise RuntimeError("can't start new thread")

    monkeypatch.setattr(threading.Thread, 'start', cannot_start)
    try:
        with pytest.raises(RuntimeError):
            srv.process_request(a, ('127.0.0.1', 1))
        assert srv._slots.acquire(blocking=False)
    finally:
        a.close()
        b.close()
        srv.server_close()
