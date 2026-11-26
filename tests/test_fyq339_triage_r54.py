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
