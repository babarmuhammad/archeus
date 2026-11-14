"""The gaps in archeus/api/server.py request framing and the head of _serve: the
Content-Length forms `_length` refuses, a stalled body, a length over the bound, and
the origin gate with enforcement off.

Handlers are built with object.__new__ and no socket: rfile is a scripted reader, the
headers are an HTTPMessage, and the api is a fake. _respond is captured. routes.match
is pinned to one route. No network, no real socket, no subprocess, no real home.

Not written here, on purpose: a negative Content-Length (-5) is documented in
server._length as a deliberate no-body length, and test_gaps_api_server.py pins that a
negative length is never a read length. The keep-alive desync it can cause is an open
owner question, not a strict xfail. The token-in-query, Host-before-fetch order,
busy and stopping refusals are already pinned by test_gaps_api_server.py and
test_pins_api_server.py.
"""

import io
import socket
from http.client import HTTPMessage
import threading
from types import SimpleNamespace

import pytest

from archeus.api import auth, routes, server

PORT = 8777
HOST = '127.0.0.1:%d' % PORT


class _RFile:
    def __init__(self, data=b'', fail=None):
        self._buf, self._size, self._fail = io.BytesIO(data), len(data), fail

    def read(self, n=-1):
        if self._fail is not None:
            raise self._fail
        return self._buf.read(n)

    def read1(self, n):
        return b''

    def remaining(self):
        return self._size - self._buf.tell()


class _Api:
    def __init__(self, attested=auth.USER, enforced=False):
        self.origin = auth.Origin(PORT)
        self.stopping = False
        self.requests = threading.BoundedSemaphore(4)
        self.origin_enforcement_enabled = enforced
        self._attested = attested

    def attest(self, peer):
        return self._attested


def _handler(headers, rfile, api=None):
    h = object.__new__(server.Handler)
    h.server = SimpleNamespace(api=api or _Api())
    h.command, h.path = 'POST', '/v1/missions'
    h.headers = HTTPMessage()
    for k, v in headers:
        h.headers[k] = v
    h.client_address = ('127.0.0.1', 4321)
    h.rfile, h.wfile = rfile, io.BytesIO()
    h.connection = SimpleNamespace(shutdown=lambda how: None, settimeout=lambda s: None)
    h.close_connection = False
    h._status = None
    h.answers = []
    h._respond = lambda status, obj, resp_headers=None: h.answers.append(
        (status, obj, dict(resp_headers or {})))
    return h


def _serve(monkeypatch, headers, rfile, api=None):
    route = routes.Route('POST', '/v1/missions', lambda req: (200, {'ok': True}), None,
                         None, {'type': 'object'}, None)
    monkeypatch.setattr(routes, 'match', lambda m, p: (route, {}))
    h = _handler([('Host', HOST)] + headers, rfile, api)
    h._serve()
    return h


@pytest.mark.parametrize('headers, expected', [
    ([('Content-Length', '2'), ('Content-Length', '2')], None),
    ([('Content-Length', '5'), ('Transfer-Encoding', 'chunked')], None),
    ([('Content-Length', '+5')], None),
    ([('Content-Length', '５')], None),
    ([('Content-Length', '²')], None),
    ([('Content-Length', '')], 0),
    ([('Content-Length', '7')], 7),
    ([], 0),
])
def test_length_refusals_table(headers, expected):
    assert _handler(headers, _RFile())._length() == expected


def test_stalled_body_is_dropped_without_answer(monkeypatch):
    h = _serve(monkeypatch, [('Content-Length', '5')],
               _RFile(fail=socket.timeout('stalled')))
    assert h.close_connection is True
    assert h.answers == []


def test_over_limit_length_is_not_read_and_is_refused_413(monkeypatch):
    body = b'x' * 64
    rfile = _RFile(body)
    h = _serve(monkeypatch, [('Content-Length', str(server.MAX_BODY + 1))], rfile)
    assert [(a[0], a[1]['error']) for a in h.answers] == [(413, 'payload_too_large')]
    assert rfile.remaining() == len(body)
    assert h.close_connection is True and h._unread is True


def test_origin_gate_with_enforcement_off_requires_user(monkeypatch):
    body = b'{"title": "t"}'
    refused = _serve(monkeypatch, [('Content-Length', str(len(body)))], _RFile(body),
                     api=_Api(attested='execution'))
    assert [(a[0], a[1]['error'], a[1]['detail']) for a in refused.answers] == [
        (403, 'origin_refused', {'origin': 'execution'})]
    passed = _serve(monkeypatch, [('Content-Length', str(len(body)))], _RFile(body),
                    api=_Api(attested=auth.USER))
    assert [a[0] for a in passed.answers] == [200]
