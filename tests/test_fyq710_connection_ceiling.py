"""A connection past the ceiling gets no handler thread (fyq710).

`api/server.py` reads the request body before it takes a request slot, so a
connection holds its thread from accept until the body arrives. Without a
ceiling on connections, any local peer can open many sockets that send a
Content-Length and no body, and each one parks a thread.
"""

import socket
import threading
import time

from archeus.api import server


def test_a_connection_is_answered_when_a_place_frees_shortly_after(monkeypatch):
    # an answered request keeps its place until its thread ends: a quick client met that
    monkeypatch.setattr(server, 'MAX_CONNECTIONS', 1)
    first = []

    class Slow:
        def __init__(self, request, client_address, srv):
            request.sendall(b'ok')
            if not first:
                first.append(request)
                time.sleep(0.2)

    monkeypatch.setattr(server, 'Handler', Slow)
    srv = server.Server(object(), 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        for _ in range(2):
            with socket.create_connection(srv.server_address, timeout=5) as s:
                assert s.recv(2) == b'ok'
    finally:
        srv.shutdown()
        srv.server_close()


def test_a_connection_past_the_ceiling_gets_no_handler_thread(monkeypatch):
    monkeypatch.setattr(server, 'MAX_CONNECTIONS', 4, raising=False)
    release = threading.Event()
    entered = []

    class Parked:
        def __init__(self, request, client_address, srv):
            entered.append(request)
            release.wait(5)

    monkeypatch.setattr(server, 'Handler', Parked)
    srv = server.Server(object(), 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    socks = []
    try:
        for _ in range(5):
            socks.append(socket.create_connection(srv.server_address, timeout=5))
        deadline = time.monotonic() + 2
        while len(entered) < 5 and time.monotonic() < deadline:
            time.sleep(0.01)
        assert len(entered) <= 4
    finally:
        release.set()
        srv.shutdown()
        srv.server_close()
        for s in socks:
            s.close()
