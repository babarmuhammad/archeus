"""Triage r54 fixes on the archeus worktree (fyq338): one section per row.

Seams: the proxy handler is a plain class, the process layer's Popen is replaced
by a fake whose communicate never returns, the latch and style files live under
tmp_path. The only socket is 127.0.0.1 port 0.
"""

import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import config as _c
from claude_sessions import proxy_base


class _Idle(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass


# ── row 2: proxy server threads and handler timeout ──

def test_proxy_server_threads_are_daemons_that_do_not_block_close():
    assert proxy_base.Server.daemon_threads is True
    assert proxy_base.Server.block_on_close is False


def test_proxy_handlers_get_a_read_timeout_so_an_idle_connection_cannot_pin_a_thread():
    srv = proxy_base.make_server(0, _Idle, 'idle')
    try:
        assert 0 < srv.RequestHandlerClass.timeout <= 60
    finally:
        srv.server_close()
