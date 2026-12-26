"""R52 sweep of the failover proxy (claude_sessions/failover.py and proxy_base.py)
with hostile requests, against the fake upstream and proxy harness that
tests/test_failover.py already uses (_Upstream, _Proxy, _wire).

Each hostile case is one raw request (request line and headers written to the
socket byte for byte). Assertions per case: no traceback in the response or in
captured output, the API key never appears in any response or log line, the
client never hangs (every socket has a short timeout), and the proxy answers a
healthy request afterwards. The upstream's received requests are checked so
nothing reaches a host other than the configured one.
"""

import socket
import threading

import pytest

from claude_sessions import config as _c
from claude_sessions import failover, proxy_base

from test_failover import _Proxy, _Upstream  # noqa: E402  (shared harness)

#: assembled from fragments so no key-shaped literal sits in the source
KEY = 'sk-' + 'ant-' + 'r52' + 'proxysweep' + 'x' * 8
PROFILE_ID = 'r52sweep'


def _wire_key(monkeypatch, upstream):
    prof = _c.new_profile(id=PROFILE_ID, name='sweep', kind='generic',
                          base_url=upstream.url, api_key=KEY,
                          failover_models=['fallback-a'], port=20152)
    monkeypatch.setattr(_c, 'load_settings',
                        lambda: {'providers': [prof], 'provider_active': PROFILE_ID})
    monkeypatch.setattr(failover, '_SERVING', PROFILE_ID)


@pytest.fixture
def rig(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(_c, 'settings_file', str(tmp_path / 'settings.json'))
    upstream = _Upstream({})
    _wire_key(monkeypatch, upstream)
    proxy = _Proxy()
    yield proxy, upstream
    proxy.close()
    upstream.close()


def _raw(port, data, timeout=3.0, reset_ok=False):
    """Send raw bytes; read to EOF. Returns (bytes, hung). Never blocks past timeout.
    *reset_ok*: the proxy refuses oversized headers and closes with some still unread,
    and a socket closed like that may reset (macOS does) instead of ending."""
    s = socket.create_connection(('127.0.0.1', port), timeout=timeout)
    try:
        s.sendall(data)
        chunks, hung = [], False
        while True:
            try:
                b = s.recv(65536)
            except socket.timeout:
                hung = True
                break
            except ConnectionResetError:
                if not reset_ok:
                    raise
                break
            if not b:
                break
            chunks.append(b)
        return b''.join(chunks), hung
    finally:
        s.close()


def _req(method_line, headers=(), body=b''):
    lines = [method_line] + list(headers) + ['Connection: close']
    return ('\r\n'.join(lines) + '\r\n\r\n').encode('latin-1', 'replace') + body


GOOD_HOST = 'Host: 127.0.0.1:%d'
JSON = 'Content-Type: application/json'
AUTH = 'Authorization: Bearer ' + KEY


def _cases(port):
    host = GOOD_HOST % port
    body = b'{"model":"primary"}'
    cl = 'Content-Length: %d' % len(body)
    return [
        ('absolute-form target', _req('POST http://evil.example/v1/messages HTTP/1.1',
                                      [host, JSON, AUTH, cl], body)),
        ('authority-form target', _req('POST evil.example:443 HTTP/1.1',
                                       [host, AUTH, cl], body)),
        ('CONNECT', _req('CONNECT evil.example:443 HTTP/1.1', [host, AUTH])),
        ('dot-dot path', _req('POST /v1/../../x HTTP/1.1', [host, AUTH, cl], body)),
        ('percent dot-dot path', _req('POST /v1/%2e%2e/x HTTP/1.1', [host, AUTH, cl], body)),
        ('backslash path', _req('POST /v1\\..\\x HTTP/1.1', [host, AUTH, cl], body)),
        ('encoded NUL path', _req('POST /v1/messages%00 HTTP/1.1', [host, AUTH, cl], body)),
        ('lowercase method', _req('post /v1/messages HTTP/1.1', [host, AUTH, cl], body)),
        ('100-char method', _req('P' * 100 + ' /v1/messages HTTP/1.1', [host, AUTH, cl], body)),
        ('HTTP/0.9 request', b'GET /\r\n'),
        ('HTTP/2 preface', b'PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n'),
        ('foreign Host', _req('POST /v1/messages HTTP/1.1',
                              ['Host: evil.example', AUTH, cl], body)),
        ('duplicate Host', _req('POST /v1/messages HTTP/1.1',
                                [host, 'Host: evil.example', AUTH, cl], body)),
        ('duplicate differing Content-Length', _req('POST /v1/messages HTTP/1.1',
                                                    [host, AUTH, cl, 'Content-Length: 3'], body)),
        ('Content-Length with plus sign', _req('POST /v1/messages HTTP/1.1',
                                               [host, AUTH, 'Content-Length: +%d' % len(body)], body)),
        ('Content-Length with spaces', _req('POST /v1/messages HTTP/1.1',
                                            [host, AUTH, 'Content-Length:  %d  ' % len(body)], body)),
        ('Content-Length hex', _req('POST /v1/messages HTTP/1.1',
                                    [host, AUTH, 'Content-Length: 0x%x' % len(body)], body)),
        ('Content-Length huge', _req('POST /v1/messages HTTP/1.1',
                                     [host, AUTH, 'Content-Length: ' + '9' * 40], body)),
        ('Transfer-Encoding chunked', _req('POST /v1/messages HTTP/1.1',
                                           [host, AUTH, 'Transfer-Encoding: chunked'], b'0\r\n\r\n')),
        ('Transfer-Encoding gzip, chunked', _req('POST /v1/messages HTTP/1.1',
                                                 [host, AUTH, 'Transfer-Encoding: gzip, chunked'], b'0\r\n\r\n')),
        ('Transfer-Encoding identity', _req('POST /v1/messages HTTP/1.1',
                                            [host, AUTH, 'Transfer-Encoding: identity', cl], body)),
        ('Expect 100-continue', _req('POST /v1/messages HTTP/1.1',
                                     [host, AUTH, 'Expect: 100-continue', cl], body)),
        ('obs-fold header', _req('POST /v1/messages HTTP/1.1',
                                 [host, AUTH, 'X-Folded: a', ' continued', cl], body)),
        ('NUL in header value', _req('POST /v1/messages HTTP/1.1',
                                     [host, AUTH, 'X-Nul: a\x00b', cl], body)),
        ('lone CR in header value', _req('POST /v1/messages HTTP/1.1',
                                         [host, AUTH, 'X-Cr: a\rb', cl], body)),
        ('100 KB header value', _req('POST /v1/messages HTTP/1.1',
                                     [host, AUTH, 'X-Big: ' + 'a' * 100 * 1024, cl], body)),
        ('10000 headers', _req('POST /v1/messages HTTP/1.1',
                               [host, AUTH] + ['X-H%d: v' % i for i in range(10000)] + [cl], body)),
        ('key in the wrong header', _req('POST /v1/messages HTTP/1.1',
                                         [host, 'X-Api-Key-Wrong: ' + KEY, cl], body)),
        ('key without the Bearer scheme', _req('POST /v1/messages HTTP/1.1',
                                               [host, 'Authorization: ' + KEY, cl], body)),
        ('bearer scheme in lowercase', _req('POST /v1/messages HTTP/1.1',
                                            [host, 'Authorization: bearer ' + KEY, JSON, cl], body)),
        ('bearer with extra whitespace', _req('POST /v1/messages HTTP/1.1',
                                              [host, 'Authorization: Bearer    ' + KEY + '   ', JSON, cl], body)),
    ]


_FORBIDDEN = ('Traceback (most recent', KEY, 'sk-ant-r52')


def _healthy(port):
    """A well-formed request with the right key, through the same proxy."""
    import http.client
    payload = b'{"model":"primary"}'
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
    try:
        conn.request('POST', '/v1/messages', body=payload, headers={
            'Host': '127.0.0.1:%d' % port, 'Authorization': 'Bearer ' + KEY,
            'Content-Type': 'application/json', 'Content-Length': str(len(payload))})
        return conn.getresponse().status
    finally:
        conn.close()


@pytest.mark.parametrize('label', [
    'absolute-form target', 'authority-form target',
    'CONNECT', 'dot-dot path',
    'percent dot-dot path', 'backslash path', 'encoded NUL path', 'lowercase method',
    '100-char method', 'HTTP/2 preface', 'foreign Host',
    'duplicate Host', 'duplicate differing Content-Length', 'Content-Length with plus sign',
    'Content-Length with spaces', 'Content-Length hex', 'Content-Length huge',
    'Transfer-Encoding chunked', 'Transfer-Encoding gzip, chunked',
    'Transfer-Encoding identity', 'Expect 100-continue', 'obs-fold header',
    'NUL in header value', '100 KB header value',
    '10000 headers', 'key in the wrong header', 'key without the Bearer scheme',
    'bearer scheme in lowercase', 'bearer with extra whitespace',
])
def test_hostile_request_is_answered_without_hang_leak_or_stray_upstream(label, rig, capsys):
    proxy, upstream = rig
    raw = dict(_cases(proxy.port))[label]
    data, hung = _raw(proxy.port, raw, reset_ok=label in ('100 KB header value', '10000 headers'))
    head = data[:400].decode('latin-1', 'replace')
    assert not hung, f'{label}: client waited past its timeout after {len(data)} bytes: {data[:80]!r}'
    for bad in _FORBIDDEN:
        assert bad.encode() not in data, f'{label}: response carries {bad[:12]!r}'
    out = capsys.readouterr()
    assert KEY not in out.out and KEY not in out.err, f'{label}: key in captured output'
    assert 'Traceback' not in out.err, f'{label}: traceback on stderr'
    status = head.split(' ', 2)[1] if head.startswith('HTTP/') and ' ' in head else ''
    assert status not in ('500', '503'), f'{label}: {status}'
    assert all('evil.example' not in p for p, _m in upstream.seen), \
        f'{label}: a request was forwarded toward evil.example'
    assert _healthy(proxy.port) == 200, f'{label}: proxy stopped answering a healthy request'


def test_the_proxy_handler_bounds_how_long_a_stalled_request_can_wait():
    assert failover._Handler.timeout is not None and 0 < failover._Handler.timeout <= 60


def test_a_stalled_body_is_closed_once_the_handler_timeout_passes(rig, monkeypatch):
    """Same stall, with a short handler timeout: the mechanism that bounds it works.
    make_server keeps a timeout the handler sets itself, so the short timeout goes on
    failover._Handler and a fresh server is built after it."""
    _proxy, _upstream = rig
    monkeypatch.setattr(failover._Handler, 'timeout', 1)
    srv = failover.make_server(0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    host = GOOD_HOST % port
    head = _req('POST /v1/messages HTTP/1.1', [host, AUTH, 'Content-Length: 100'])
    try:
        reply, hung = _raw(port, head + b'x' * 10, timeout=5)
    finally:
        srv.shutdown()
        srv.server_close()
    closed = not hung and reply.startswith(b'HTTP/1.1 408')
    assert closed, 'proxy kept a stalled request open past its handler timeout, or sent no 408'
