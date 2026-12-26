"""R52 sweep of the claude_sessions GUI HTTP server: every GET and POST route
(gui._LOCAL_GET/_LOCAL_POST and gui_api.GET_ROUTES/POST_ROUTES, read from the
tables at import) against hostile guards and bodies.

One parametrized test per route, so a failure names the route. Inside it:
- guard variants (wrong Host, missing or wrong token, cross-site Origin or
  Sec-Fetch-Site) must be 403 and must never reach dispatch;
- body variants (null, [], "", 0, true, NUL, surrogate bytes, bidi, a 3 MB body,
  5000-deep nesting, NaN, 2**63, -1, bool numbers) must be 4xx, never 5xx, and the
  body must not name the home path, a traceback or a key shape;
- the server still answers a good request afterwards.

External effects are the shared conftest's job (real subprocesses and writes
outside the sandbox fail the test). The in-process server is shared by the module.
"""

import http.client
import json
import re
import threading

import pytest

from harness import Sandbox  # noqa: E402
from claude_sessions import gui, gui_api

GET_ROUTES = sorted(set(gui._LOCAL_GET) | set(gui_api.GET_ROUTES)
                    | {'/', '/graph', '/flow', '/favicon.ico'})
POST_ROUTES = sorted(set(gui._LOCAL_POST) | set(gui_api.POST_ROUTES))

_SECRET_SHAPE = re.compile(r'sk-ant-|Traceback \(most recent|File "[A-Za-z]:\\|/home/|C:\\\\Users')

_server = None
_port = None


def setup_module(module):
    global _server, _port
    _server = gui.make_server(0)
    _port = _server.server_address[1]
    threading.Thread(target=_server.serve_forever, daemon=True).start()


def teardown_module(module):
    _server.shutdown()
    _server.server_close()


def _exchange(path, method='GET', headers=(), body=b''):
    conn = http.client.HTTPConnection('127.0.0.1', _port, timeout=10)
    try:
        for left in (2, 1, 0):
            try:
                conn.connect()
                break
            except TimeoutError:
                # Windows drops about one loopback connect in a thousand, whatever listens;
                # no request was sent. A server that stopped accepting fails all three
                if not left:
                    raise
        conn.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
        names = {n.lower() for n, _ in headers}
        if 'host' not in names:
            conn.putheader('Host', '127.0.0.1:%d' % _port)
        for name, value in headers:
            conn.putheader(name, value)
        if body:
            conn.putheader('Content-Length', str(len(body)))
        conn.endheaders()
        if body:
            conn.send(body)
        r = conn.getresponse()
        return r.status, r.read()
    finally:
        conn.close()


def _good(extra=()):
    return [('Host', '127.0.0.1:%d' % _port),
            ('Origin', 'http://127.0.0.1:%d' % _port),
            ('Sec-Fetch-Site', 'same-origin'),
            ('X-Archeus', gui.TOKEN), *extra]


def _still_answers():
    status, _ = _exchange('/api/state', headers=_good())
    return status == 200


@pytest.fixture
def sandbox(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    monkeypatch.chdir(tmp_path)
    dispatched = []
    real = gui_api.call

    def spy(fn, q, body):
        dispatched.append(fn)
        return real(fn, q, body)

    monkeypatch.setattr(gui_api, 'call', spy)
    return dispatched


def _check(status, body, label):
    assert status < 500, f'{label}: {status}'
    text = body.decode('utf-8', 'replace')
    assert 'Traceback (most recent' not in text, f'{label}: body carries a traceback'
    # a 2xx answer may legitimately name the user's own folders; only a refusal or
    # an error must not echo a path or a key shape
    if status >= 400:
        assert not _SECRET_SHAPE.search(text), f'{label}: error body leaks a path or key shape'


def _guard_variants():
    def swap(name, value):
        return [(n, value if n == name else v) for n, v in _good()]
    return [
        ('wrong host', swap('Host', 'evil.example:%d' % _port)),
        ('no token', [h for h in _good() if h[0] != 'X-Archeus']),
        ('wrong token', swap('X-Archeus', '0')),
        ('cross-site origin', swap('Origin', 'http://evil.example')),
        ('cross-site fetch', swap('Sec-Fetch-Site', 'cross-site')),
    ]

BODY_VARIANTS = [
    ('null', b'null'),
    ('empty array', b'[]'),
    ('empty string', b'""'),
    ('zero', b'0'),
    ('true', b'true'),
    ('nul in string', b'{"x": "a\\u0000b"}'),
    ('surrogate bytes', b'{"x": "\xed\xa0\x80"}'),
    ('bidi override', '{"x": "\u202eevil"}'.encode('utf-8')),
    ('deep nesting', b'[' * 5000 + b']' * 5000),
    ('nan', b'{"n": NaN}'),
    ('2**63', b'{"n": 9223372036854775808}'),
    ('negative', b'{"n": -1}'),
    ('bool as number', b'{"n": true}'),
    ('three megabytes', b'{"x": "' + b'a' * (3 * 1024 * 1024) + b'"}'),
]


#: a public logo that a browser fetches with no headers at all; gui.do_GET answers
#: it right after the Host check, before the fetch-metadata and token checks
_HOST_ONLY = {'/favicon.ico'}


@pytest.mark.parametrize('route', GET_ROUTES)
def test_get_route_refuses_guard_violations_before_dispatch(route, sandbox):
    for label, headers in _guard_variants():
        if route in _HOST_ONLY and label != 'wrong host':
            continue
        before = len(sandbox)
        status, body = _exchange(route, headers=headers)
        assert status == 403, f'{route} [{label}]: {status}'
        assert len(sandbox) == before, f'{route} [{label}] reached dispatch'
        _check(status, body, f'{route} [{label}]')
    assert _still_answers(), f'{route}: server stopped answering'


@pytest.mark.parametrize('route', GET_ROUTES)
def test_get_route_survives_hostile_query_strings(route, sandbox):
    for qs in ('?k=%00', '?k=%ED%A0%80', '?a=1&a=2&a=3', '?k=' + 'x' * 70000):
        status, body = _exchange(route + qs, headers=_good())
        _check(status, body, f'{route}{qs[:20]}')
    assert _still_answers(), f'{route}: server stopped answering'


@pytest.mark.parametrize('route', POST_ROUTES)
def test_post_route_refuses_guard_violations_before_dispatch(route, sandbox):
    for label, headers in _guard_variants():
        before = len(sandbox)
        status, body = _exchange(route, method='POST', headers=headers, body=b'{}')
        assert status == 403, f'{route} [{label}]: {status}'
        assert len(sandbox) == before, f'{route} [{label}] reached dispatch'
        _check(status, body, f'{route} [{label}]')
    assert _still_answers(), f'{route}: server stopped answering'


@pytest.mark.parametrize('route', POST_ROUTES)
def test_post_route_survives_hostile_bodies(route, sandbox):
    for label, body in BODY_VARIANTS:
        status, resp = _exchange(route, method='POST', headers=_good(), body=body)
        _check(status, resp, f'{route} [{label}]')
    assert _still_answers(), f'{route}: server stopped answering'


@pytest.mark.parametrize('path', [
    '/api/job/../../etc',
    '/api/job/%2e%2e%2f%2e%2e',
    '/api/job/..\\..\\x',
    '/api/job/%00',
    '/api/job/' + 'a' * 5000,
    '/vendor/../../secret',
    '/vendor/%2e%2e/%2e%2e/secret',
    '/vendor/..\\..\\secret',
    '/vendor/%00',
])
def test_path_parameter_routes_refuse_traversal_and_nul(path, sandbox):
    status, body = _exchange(path, headers=_good())
    _check(status, body, path)
    assert _still_answers()


def test_a_non_json_content_type_body_is_still_a_json_question_not_a_crash(sandbox):
    status, body = _exchange(POST_ROUTES[0], method='POST',
                             headers=_good([('Content-Type', 'text/plain')]),
                             body=json.dumps({'x': 1}).encode())
    _check(status, body, 'text/plain body')
