"""T-1763 · gap probes on `archeus/api/server.py` that no existing server suite reaches.

Each probe: source file:line -> the branch -> the nearest existing pin and why it misses.

1. server.py:428-429, 402-404 - a body the client cuts short (Content-Length 50, 5 bytes,
   then EOF) is a 400 invalid_request, not a 500 and not a hang. Nearest:
   test_gaps_api_server.py:240 declares lengths the bytes do not have but never
   half-closes, so the read ends on the stall timeout, not on EOF.
   -> test_a_body_cut_short_by_eof_is_a_400_not_a_hang
2. server.py:388-393 with 433-447 - a Content-Length of 5000 digits is refused in our
   shape, never an unhandled error. Nearest: test_gaps_api_server.py:224 and :240 use
   words, signs and blanks; no run-on digit string.
   -> test_a_run_on_content_length_is_refused_in_our_shape
3. auth.py:112-113 with server.py:435 - STRICT XFAIL. Two Host fields, the first the exact
   loopback name, the second foreign. RFC 9112 3.2 requires 400, and server.py:435 reads
   only the first value (`headers.get`), so the request is served. No server pin covers
   it; test_broker_bridge.py:44 pins the broker bridge only.
   -> test_a_second_host_field_refuses_the_request
4. server.py:253-254 with auth.py:58-63, and server.py:435 - non-ASCII bytes in the
   Authorization and Host headers (latin-1 str from http.server) are refused 401 and 403,
   never 500. Nearest: none; existing bearer and host tests send ASCII only.
   -> test_a_non_ascii_authorization_or_host_is_refused_not_a_500
5. auth.py:125-133 with server.py:438-439 and 548 - a cross-origin CORS preflight (OPTIONS)
   is refused 403 cross_site and carries no Access-Control-Allow-Origin. Nearest: nothing
   under tests/v1 names OPTIONS or Access-Control.
   -> test_a_cross_origin_preflight_is_refused_and_grants_nothing
6. server.py:112-122 - a NUL byte in an asset name is a 404 decided by listing membership,
   not an open. Nearest: test_pins_api_server.py:153 and test_api_auth.py:253 use separator
   and dot-dot names only.
   -> test_an_asset_name_with_a_nul_byte_is_a_404
7. server.py:525-527 - the request log carries the route template, never the query string
   or the bearer token. Nearest: test_gaps_api_server.py:515 covers stderr only; no test
   reads the archeus.core log for a request.
   -> test_the_request_log_never_carries_a_query_value_or_the_token
"""

import logging
import socket

import pytest

from archeus.api import server

PORT_LINE = 'Host: 127.0.0.1:%d'
AGENT = 'User-Agent: gaps26-probe/0.1'


@pytest.fixture
def core(archeus_home):
    from v1.judge.http import TempCore
    c = TempCore(archeus_home).start()
    yield c
    c.stop()


def _exchange(core, lines, body=b'', half_close=False):
    s = socket.create_connection(('127.0.0.1', core.port), timeout=5)
    try:
        s.sendall(('\r\n'.join(lines) + '\r\n\r\n').encode('latin-1') + body)
        if half_close:
            s.shutdown(socket.SHUT_WR)
        out = b''
        while True:
            chunk = s.recv(65536)
            if not chunk:
                break
            out += chunk
    finally:
        s.close()
    head, _, payload = out.partition(b'\r\n\r\n')
    first, *rest = head.split(b'\r\n')
    status = int(first.split()[1]) if first.startswith(b'HTTP/') else None
    headers = {}
    for line in rest:
        k, colon, v = line.partition(b':')
        if colon:
            headers[k.decode('latin-1').strip().lower()] = v.decode('latin-1').strip()
    return status, headers, payload


def _json(payload):
    import json
    return json.loads(payload)


def test_a_body_cut_short_by_eof_is_a_400_not_a_hang(core):
    lines = ['POST /v1/missions HTTP/1.1', PORT_LINE % core.port,
             'Authorization: Bearer ' + core.token, 'Content-Type: application/json',
             'Content-Length: 50', 'Connection: close', AGENT]
    status, _, payload = _exchange(core, lines, b'{"a":', half_close=True)
    assert status == 400
    assert _json(payload)['error'] == 'invalid_request'


def test_a_run_on_content_length_is_refused_in_our_shape(core):
    lines = ['POST /v1/missions HTTP/1.1', PORT_LINE % core.port,
             'Authorization: Bearer ' + core.token, 'Content-Length: ' + '9' * 5000,
             'Connection: close', AGENT]
    status, _, payload = _exchange(core, lines, half_close=True)
    assert status in (400, 413)
    assert _json(payload)['error'] in ('invalid_request', 'payload_too_large')


@pytest.mark.xfail(strict=True, reason=(
    'archeus/api/server.py:435 reads only the first Host value (headers.get) and '
    'archeus/api/auth.py:112-113 checks that one value; RFC 9112 3.2 requires 400 for two '
    'Host fields, so a second foreign Host is served (200)'))
def test_a_second_host_field_refuses_the_request(core):
    lines = ['GET /v1/health HTTP/1.1', PORT_LINE % core.port, 'Host: evil.example',
             'Connection: close', AGENT]
    status, _, _ = _exchange(core, lines)
    assert status in (400, 403)


@pytest.mark.parametrize('header, status_want, error_want', [
    ('Authorization: Bearer \xe9\xff', 401, 'unauthenticated'),
    ('Host: 127.0.0.1:%d\xff', 403, 'host_not_allowed'),
])
def test_a_non_ascii_authorization_or_host_is_refused_not_a_500(core, header, status_want,
                                                               error_want):
    lines = ['GET /v1/missions HTTP/1.1', PORT_LINE % core.port, 'Connection: close', AGENT]
    if header.startswith('Host'):
        lines[1] = header % core.port
    else:
        lines.insert(2, header)
    status, _, payload = _exchange(core, lines)
    assert (status, _json(payload)['error']) == (status_want, error_want)


@pytest.mark.parametrize('extra', [['Sec-Fetch-Site: cross-site'],
                                   ['Origin: http://evil.example']])
def test_a_cross_origin_preflight_is_refused_and_grants_nothing(core, extra):
    lines = ['OPTIONS /v1/missions HTTP/1.1', PORT_LINE % core.port,
             'Access-Control-Request-Method: POST', 'Connection: close', AGENT] + extra
    status, headers, _ = _exchange(core, lines)
    assert status == 403
    assert 'access-control-allow-origin' not in headers


def test_an_asset_name_with_a_nul_byte_is_a_404(tmp_path):
    assets = tmp_path / 'assets'
    assets.mkdir()
    (assets / 'a.js').write_bytes(b'x')
    static = server.Static(str(tmp_path))
    for name in ('a\x00.js', 'a.js\x00'):
        with pytest.raises(server.Refused) as e:
            static.asset(name)
        assert e.value.status == 404


def test_the_request_log_never_carries_a_query_value_or_the_token(core, caplog):
    caplog.set_level(logging.INFO, logger='archeus.core')
    lines = ['GET /v1/health?zz=SECRETQ HTTP/1.1', PORT_LINE % core.port,
             'Authorization: Bearer ' + core.token, 'Connection: close', AGENT]
    status, _, _ = _exchange(core, lines)
    assert status == 200
    texts = [r.getMessage() for r in caplog.records if r.name == 'archeus.core']
    assert any('/v1/health' in t for t in texts)
    assert not any('SECRETQ' in t or core.token in t for t in texts)
