"""P24 (fyq1008, review S1): a client that drips a request one byte at a time
gets cut at the request deadline, so it cannot hold every connection slot and
starve a normal request. Each drip interval is shorter than REQUEST_TIMEOUT_S,
so only a total per-request deadline drops it."""

import http.client
import socket
import threading
import time

import pytest

from claude_sessions import gui


@pytest.fixture
def server(monkeypatch):
    monkeypatch.setattr(gui, 'REQUEST_DEADLINE_S', 1.0, raising=False)
    srv = gui.make_server(0)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        yield srv.server_address[1]
    finally:
        srv.shutdown()
        srv.server_close()
        th.join(5)


def _drip(port, stop):
    socks = []
    for _ in range(gui.MAX_CONNECTIONS):
        s = socket.create_connection(('127.0.0.1', port))
        s.sendall(b'GET /api/state HTTP/1.1\r\n')
        socks.append(s)
    while not stop.is_set() and socks:
        time.sleep(0.3)
        for s in list(socks):
            try:
                s.sendall(b'X-A: 1\r\n')
            except OSError:
                socks.remove(s)
    for s in socks:
        s.close()


def test_drip_clients_do_not_starve_a_normal_request(server):
    stop = threading.Event()
    drip = threading.Thread(target=_drip, args=(server, stop), daemon=True)
    drip.start()
    try:
        time.sleep(0.5)
        c = http.client.HTTPConnection('127.0.0.1', server, timeout=3)
        c.request('GET', '/favicon.ico')
        status = c.getresponse().status
        c.close()
        assert isinstance(status, int)
    finally:
        stop.set()
        drip.join(10)
