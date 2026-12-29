"""fyq1103: the failover candidate deadline (claude_sessions/failover.py _open, _failover).

Loopback fake upstream only; no real Claude, no network off the machine.
"""

import email.message
import http.client
import json
import socket
import threading
import time

import pytest

from claude_sessions import config as _c
from claude_sessions import failover


@pytest.fixture(autouse=True)
def _isolate(monkeypatch, tmp_path):
    monkeypatch.setattr(_c, 'settings_file', str(tmp_path / 'archeus.json'))
    monkeypatch.setattr(failover, '_marker_path', lambda: str(tmp_path / 'marker'))
    monkeypatch.setattr(failover, '_marker', lambda: b'synthetic-marker')


def _serve(conn_fn):
    """One loopback listener; conn_fn(client_socket, index) handles each connection."""
    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(('127.0.0.1', 0))
    srv.listen(8)
    counter = iter(range(10 ** 6))

    def loop():
        while True:
            try:
                c, _ = srv.accept()
            except OSError:
                return
            threading.Thread(target=_run, args=(c, next(counter)), daemon=True).start()

    def _run(c, i):
        try:
            c.recv(65536)
            conn_fn(c, i)
            # drain before close: on Windows, closing with unread request bytes sends a
            # reset that can reach the client before the reply it was sent
            c.shutdown(socket.SHUT_WR)
            c.settimeout(2)
            while c.recv(65536):
                pass
        except OSError:
            pass
        finally:
            c.close()

    threading.Thread(target=loop, daemon=True).start()
    return srv, srv.getsockname()[1]


def _handler(path='/v1/messages'):
    h = object.__new__(failover._Handler)
    h.command, h.path, h.headers = 'POST', path, email.message.Message()
    return h


def test_cut_after_response_returned_does_not_shut_socket(monkeypatch):
    """Late-cancel interleaving: the timer callback runs inside cancel(), i.e. after
    getresponse() returned. A reply whose headers arrived must not be cut."""
    def reply(c, _):
        c.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 11\r\nConnection: close\r\n\r\n')
        time.sleep(0.3)
        c.sendall(b'hello world')

    srv, port = _serve(reply)
    monkeypatch.setattr(_c, 'provider_upstream', lambda prof: 'http://127.0.0.1:%d' % port)

    class LateCancelTimer:
        def __init__(self, interval, fn, args=()):
            self.fn, self.args = fn, args

        def start(self):
            pass

        def cancel(self):
            self.fn(*self.args)

    monkeypatch.setattr(failover.threading, 'Timer', LateCancelTimer)
    try:
        conn, resp = _handler()._open({}, b'{}', timeout=5.0)
        try:
            assert resp.status == 200
            assert resp.read() == b'hello world'
        finally:
            conn.close()
    finally:
        srv.close()


@pytest.mark.xfail(strict=True, reason=(
    'FIX-NEXT: the candidate deadline starts after connect and send, because the socket '
    'exists only after conn.request(). Covering connect needs an explicit conn.connect() '
    'before the deadline, which the pinned fakes in test_r52_leaks_3, test_r52_failover_leak_1 '
    'and test_r52_t2221_a do not provide; the overrun is bounded by _CONNECT_TIMEOUT '
    'until a card gives those fakes a connect().'))
def test_slow_connect_counts_against_candidate_deadline(monkeypatch):
    """Connect (0.6 s) plus reply (0.6 s) must not outlive a 1.0 s candidate deadline."""
    real_connect = http.client.HTTPConnection.connect

    def slow_connect(self):
        time.sleep(0.6)
        real_connect(self)

    def reply(c, _):
        time.sleep(0.6)
        c.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok')

    srv, port = _serve(reply)
    monkeypatch.setattr(_c, 'provider_upstream', lambda prof: 'http://127.0.0.1:%d' % port)
    monkeypatch.setattr(http.client.HTTPConnection, 'connect', slow_connect)
    try:
        with pytest.raises(TimeoutError, match='timed out'):
            _handler()._open({}, b'{}', timeout=1.0)
    finally:
        srv.close()


def test_deadline_cut_during_headers_is_a_timeout(monkeypatch):
    """A cut while waiting for headers is reported as a timeout, not a raw socket error."""
    def reply(c, _):
        # a drip of header lines, each gap under the per-read timeout: only the deadline cut can end it
        c.sendall(b'HTTP/1.1 200 OK\r\n')
        end = time.monotonic() + 3
        while time.monotonic() < end:
            c.sendall(b'X-Drip: 1\r\n')
            time.sleep(0.3)

    srv, port = _serve(reply)
    monkeypatch.setattr(_c, 'provider_upstream', lambda prof: 'http://127.0.0.1:%d' % port)
    try:
        with pytest.raises(TimeoutError, match='timed out'):
            _handler()._open({}, b'{}', timeout=1.0)
    finally:
        srv.close()


def test_slow_error_body_is_bounded_by_the_candidate_deadline(monkeypatch):
    """A 500 whose body drips for 15 s must not hold the candidate past its deadline."""
    calls = []

    def reply(c, i):
        calls.append(i)
        if i == 0:
            c.sendall(b'HTTP/1.1 500 Internal\r\nContent-Length: 100000\r\nConnection: close\r\n\r\n')
            end = time.monotonic() + 15
            while time.monotonic() < end:
                c.sendall(b'x')
                time.sleep(0.2)
        else:
            c.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok')

    srv, port = _serve(reply)
    monkeypatch.setattr(_c, 'provider_upstream', lambda prof: 'http://127.0.0.1:%d' % port)
    monkeypatch.setattr(failover, '_FIRST_BYTE_TIMEOUT', 2.0)
    monkeypatch.setattr(failover, '_cooling', {})
    monkeypatch.setattr(failover, 'candidates', lambda primary, prof: ['a', 'b'])
    monkeypatch.setattr(failover._Handler, '_profile', lambda self: {'id': 'p'})
    notes = []
    monkeypatch.setattr(failover._Handler, '_note', lambda self, *a: notes.append(a))
    monkeypatch.setattr(failover._Handler, '_learn', lambda self, *a: None)
    relayed = []
    monkeypatch.setattr(failover._Handler, '_relay', lambda self, resp, conn, extra: relayed.append(resp.status))
    h = _handler()
    h.rfile = None
    h.wfile = None
    t0 = time.monotonic()
    try:
        h._failover(json.dumps({'model': 'a'}).encode())
    finally:
        srv.close()
    elapsed = time.monotonic() - t0
    assert calls == [0, 1]
    assert relayed == [200]
    # the old code waits out the whole 15 s drip; the 2 s budgets leave room for a loaded machine
    assert elapsed < 9.0, (elapsed, notes)
