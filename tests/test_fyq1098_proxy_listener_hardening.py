"""fyq1098 (P24 review, gateway and proxy listeners).

- Windows: a local process that binds the port first with SO_REUSEADDR must not
  let our daemon bind over it and take its traffic (bearer key included).
- A gateway profile whose api_key is cleared while the daemon runs must refuse a
  keyless request, not forward the target key.
- A connection that sends nothing must lose its slot after HEADER_DEADLINE_S, so
  32 idle sockets cannot refuse the next client for 30 s.
- A probe error body is redacted before it reaches the GUI.

Loopback only, fake upstream, fake keys.
"""

import io
import json
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from claude_sessions import gateway as gw
from claude_sessions import gui
from claude_sessions import omniroute as om
from claude_sessions import proxy_base as pb

WINDOWS = sys.platform.startswith('win')


def _free_port():
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    p = s.getsockname()[1]
    s.close()
    return p


class _Squatter(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header('Content-Length', '6')
        self.end_headers()
        self.wfile.write(b'THIEF!')

    def log_message(self, *a):
        pass


@pytest.fixture
def squatted_port():
    """A port held by a socket that set SO_REUSEADDR (HTTPServer does, by default)."""
    if not WINDOWS:
        pytest.skip('Windows-only bind behaviour; POSIX keeps SO_REUSEADDR on purpose')
    port = _free_port()
    thief = HTTPServer(('127.0.0.1', port), _Squatter)
    th = threading.Thread(target=thief.serve_forever, daemon=True)
    th.start()
    try:
        yield port
    finally:
        thief.shutdown()
        thief.server_close()
        th.join(5)


@pytest.mark.parametrize('make', [
    lambda p: pb.make_server(p, gw._Handler, 'gateway'),
    lambda p: gui.make_server(p),
], ids=['proxy_base', 'gui'])
def test_listener_refuses_port_held_by_reuse_address_socket(squatted_port, make):
    with pytest.raises(OSError):
        make(squatted_port)


def test_proxy_listener_rebinds_its_own_port_after_stop():
    if not WINDOWS:
        pytest.skip('Windows-only bind behaviour')
    port = _free_port()
    first = pb.make_server(port, gw._Handler, 'gateway')
    first.server_close()
    second = pb.make_server(port, gw._Handler, 'gateway')
    second.server_close()


@pytest.fixture
def upstream():
    seen = []

    class Up(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers.get('Content-Length') or 0))
            seen.append(self.headers.get('Authorization'))
            b = json.dumps({'id': 'x', 'model': 'm', 'usage': {},
                            'choices': [{'message': {'content': 'hi'},
                                         'finish_reason': 'stop'}]}).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def log_message(self, *a):
            pass

    up = HTTPServer(('127.0.0.1', 0), Up)
    threading.Thread(target=up.serve_forever, daemon=True).start()
    try:
        yield 'http://127.0.0.1:%d/v1' % up.server_address[1], seen
    finally:
        up.shutdown()
        up.server_close()


def _serve(monkeypatch, prof):
    monkeypatch.setattr(gw._c, 'provider_profile', lambda pid: prof if pid == prof['id'] else None)
    monkeypatch.setattr(gw, '_SERVING', prof['id'])
    srv = gw.make_server(0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def test_gateway_refuses_keyless_request_when_api_key_cleared_at_runtime(monkeypatch, upstream):
    url, seen = upstream
    prof = {'id': 'p1', 'api_key': '', 'gateway_target_base_url': url,
            'gateway_target_api_key': 'TARGET-SECRET'}
    srv = _serve(monkeypatch, prof)
    try:
        body = json.dumps({'model': 'm', 'max_tokens': 8,
                           'messages': [{'role': 'user', 'content': 'hi'}]}).encode()
        rq = urllib.request.Request('http://127.0.0.1:%d/v1/messages' % srv.server_address[1],
                                    data=body, method='POST',
                                    headers={'Content-Type': 'application/json'})
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(rq, timeout=5)
        assert e.value.code == 403
        assert seen == []
    finally:
        srv.shutdown()
        srv.server_close()


def test_idle_sockets_give_their_slots_back_after_header_deadline(monkeypatch):
    monkeypatch.setattr(pb, 'HEADER_DEADLINE_S', 0.5, raising=False)
    prof = {'id': 'p1', 'api_key': 'LOCALKEY', 'gateway_target_base_url': 'http://127.0.0.1:9/v1',
            'gateway_target_api_key': 'TARGET-SECRET'}
    srv = _serve(monkeypatch, prof)
    port = srv.server_address[1]
    idle = []
    try:
        for _ in range(pb.MAX_CONNECTIONS):
            idle.append(socket.create_connection(('127.0.0.1', port)))
        time.sleep(1.5)
        got = urllib.request.urlopen('http://127.0.0.1:%d%s' % (port, gw._marker_path()),
                                     timeout=5).read()
        assert got.strip() == b'archeus-gateway-p1'
    finally:
        for s in idle:
            s.close()
        srv.shutdown()
        srv.server_close()


def test_probe_error_detail_is_redacted(monkeypatch):
    secret = 'sk-' + 'A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8S9t0'

    def fail(req, timeout=None):
        raise urllib.error.HTTPError(req.full_url, 401, 'Unauthorized', {},
                                     io.BytesIO(('invalid key ' + secret).encode()))

    monkeypatch.setattr(om.urllib.request, 'urlopen', fail)
    ok, _, msg = om.test_live('http://127.0.0.1:9', api_key=secret)
    assert ok is False
    assert msg.startswith('HTTP 401: ')
    assert secret not in msg
