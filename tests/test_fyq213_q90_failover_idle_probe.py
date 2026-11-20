"""fyq213 probe for owner answer Q90: after the commit point, a streamed upstream
body that stalls must end the relay and close the client once the idle bound
passes. Strict xfail until the fix flips it. The bound is patched small; the
fake upstream stalls for 30 s and is released in teardown.
"""

import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from claude_sessions import config as _c
from claude_sessions import failover


@pytest.fixture(autouse=True)
def _isolate_state(monkeypatch, tmp_path):
    monkeypatch.setattr(_c, 'settings_file', str(tmp_path / 'archeus.json'))


@pytest.mark.xfail(strict=True, reason="Q90: after the commit point the upstream socket has no idle bound, so a stalled body keeps the client waiting")
def test_q90_stalled_upstream_body_ends_the_relay(monkeypatch):
    release = threading.Event()

    class Stall(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def log_message(self, *a):
            pass

        def do_POST(self):
            n = int(self.headers.get('Content-Length') or 0)
            if n:
                self.rfile.read(n)
            self.send_response(200)
            self.send_header('Content-Type', 'text/event-stream')
            self.end_headers()
            self.wfile.write(b'data: 1\n\n')
            self.wfile.flush()
            release.wait(30)

    up = ThreadingHTTPServer(('127.0.0.1', 0), Stall)
    up.daemon_threads = True
    threading.Thread(target=up.serve_forever, daemon=True).start()
    prof = _c.new_profile(id='p1', name='test', kind='generic',
                          base_url='http://127.0.0.1:%d' % up.server_address[1],
                          api_key='k', failover_models=[], port=20129)
    monkeypatch.setattr(_c, 'load_settings',
                        lambda: {'providers': [prof], 'provider_active': 'p1'})
    monkeypatch.setattr(failover, '_SERVING', 'p1')
    monkeypatch.setattr(failover, '_IDLE_TIMEOUT', 0.5, raising=False)
    px = failover.make_server(0)
    threading.Thread(target=px.serve_forever, daemon=True).start()
    try:
        body = json.dumps({'model': 'a'}).encode()
        s = socket.create_connection(('127.0.0.1', px.server_address[1]), timeout=4)
        host = '127.0.0.1:%d' % px.server_address[1]
        s.sendall(b'POST /v1/messages HTTP/1.1\r\nHost: ' + host.encode() + b'\r\nAuthorization: Bearer k\r\n'
                  b'Content-Type: application/json\r\nContent-Length: %d\r\n'
                  b'Connection: close\r\n\r\n' % len(body) + body)
        got = b''
        while True:
            chunk = s.recv(4096)   # socket.timeout here means the proxy kept the client waiting
            if not chunk:
                break
            got += chunk
        assert b'data: 1' in got
    finally:
        release.set()
        px.shutdown()
        px.server_close()
        up.shutdown()
        up.server_close()
