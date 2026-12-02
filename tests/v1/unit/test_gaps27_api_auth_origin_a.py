"""Card T-1911 (P20 probe): the local HTTP API's token auth, origin checks, presence and
request parsing, called directly with fake handlers. No socket, no process, no real home.

Passing probes pin edge behaviour that is correct. Strict xfails name three source
defects: server.py:443 (case-variant query token names pass the token_in_url refusal),
server.py:472 (a second, conflicting Authorization header is ignored) and auth.py:151
(loopback_peer is a prefix test, so it takes a host name for an address).
"""

import io
import logging
import os
import threading
from http.client import HTTPMessage
from types import SimpleNamespace

import pytest

from archeus.api import auth, presence, routes, server

PORT = 8777
HOST = '127.0.0.1:%d' % PORT
GOOD = 'dev_' + 'A' * 43


class _RFile:
    def __init__(self, data=b'', fail=None):
        self._buf, self._fail = io.BytesIO(data), fail

    def read(self, n=-1):
        if self._fail is not None:
            raise self._fail
        return self._buf.read(n)

    def read1(self, n):
        return b''


class _Api:
    def __init__(self):
        self.origin = auth.Origin(PORT)
        self.stopping = False
        self.requests = threading.BoundedSemaphore(4)
        self.origin_enforcement_enabled = False
        self.seen = {}

    def attest(self, peer):
        return auth.USER

    def authenticate(self, header):
        if auth.bearer(header) != GOOD:
            return None, None
        return {'principal_id': 'p1', 'device_id': 'd1', 'scopes': ('observe',),
                'origin': 'local'}, 'h'


def _route(calls):
    def handler(req):
        calls.append(req.body)
        return 200, {'ok': True}
    return routes.Route('POST', '/v1/missions', handler, 'observe', None,
                        {'type': 'object'}, None)


def _serve(monkeypatch, headers, body=b'', *, method='POST', path='/v1/missions'):
    calls, answers = [], []
    monkeypatch.setattr(routes, 'match', lambda m, p: (_route(calls), {}))
    h = object.__new__(server.Handler)
    h.server = SimpleNamespace(api=_Api())
    h.command, h.path = method, path
    h.headers = HTTPMessage()
    for k, v in headers:
        h.headers[k] = v
    h.client_address = ('127.0.0.1', 4321)
    h.rfile, h.wfile = _RFile(body), io.BytesIO()
    h.connection = SimpleNamespace(shutdown=lambda how: None, settimeout=lambda s: None)
    h.close_connection = False
    h._status = None
    h._respond = lambda status, obj, resp_headers=None: answers.append((status, obj))
    h._serve()
    return h, answers, calls


def _auth_headers(extra=(), body=b''):
    return [('Host', HOST), ('Authorization', 'Bearer ' + GOOD),
            ('Content-Length', str(len(body)))] + list(extra)


def _origin():
    return auth.Origin(PORT)


# ── bearer: the Authorization scheme and token shape ──

def test_bearer_scheme_is_case_insensitive_in_every_case_form():
    assert auth.bearer('BEARER ' + GOOD) == GOOD
    assert auth.bearer('bEaReR ' + GOOD) == GOOD


def test_bearer_refuses_a_tab_or_a_leading_space_as_the_separator():
    assert auth.bearer('Bearer\t' + GOOD) is None
    assert auth.bearer(' Bearer ' + GOOD) is None


def test_bearer_refuses_an_empty_device_body():
    assert auth.bearer('Bearer dev_') is None


def test_bearer_never_returns_a_token_with_a_space_inside_it():
    assert auth.bearer('Bearer ' + GOOD + ' extra') != GOOD


# ── Origin.host_ok: the Host header names exactly the loopback origin ──

@pytest.mark.parametrize('host', [
    'LOCALHOST:8777', 'localhost:8777', '127.0.0.1.nip.io:8777', '127.0.0.1.:8777',
    '[::1]:8777', '127.0.0.1:8777/x', 'evil.com@127.0.0.1:8777', 'localhost.evil.com:8777',
    '127.0.0.1:08777', 'http://127.0.0.1:8777', '127.0.0.1:8777:8777', '127.0.0.1:87770',
    '127.0.0.1',
])
def test_host_header_spoofs_are_refused(host):
    assert _origin().host_ok(host) is False


def test_the_exact_loopback_host_is_the_only_local_host():
    assert _origin().host_ok(HOST) is True


# ── Origin.fetch_ok: the Origin must be the one the Host names ──

@pytest.mark.parametrize('origin_value', [
    'http://localhost.evil.com:8777', 'http://127.0.0.1.nip.io:8777', 'http://[::1]:8777',
    'HTTP://127.0.0.1:8777', 'http://127.0.0.1:8777/', 'http://127.0.0.1:8777.',
    'http://127.0.0.1:80', 'http://127.0.0.1', 'https://127.0.0.1:8777', 'null',
])
def test_an_origin_other_than_the_host_own_is_refused(origin_value):
    assert _origin().fetch_ok({'Host': HOST, 'Origin': origin_value}) is False


def test_the_host_own_origin_is_accepted():
    assert _origin().fetch_ok({'Host': HOST, 'Origin': 'http://127.0.0.1:8777'}) is True


def test_fetch_ok_only_pairs_a_host_with_its_https_origin_so_host_ok_is_the_gate():
    assert _origin().fetch_ok({'Host': 'evil.example:8777',
                               'Origin': 'https://evil.example:8777'}) is True
    assert _origin().fetch_ok({'Host': 'evil.example:8777',
                               'Origin': 'http://evil.example:8777'}) is False
    assert _origin().host_ok('evil.example:8777') is False


def test_a_sec_fetch_site_value_is_compared_exactly():
    assert _origin().fetch_ok({'Host': HOST, 'Sec-Fetch-Site': 'Same-Origin'}) is False


# ── server: the Host, origin and query gates, through the real _serve ──

@pytest.mark.parametrize('host', [
    'localhost:8777', 'evil.example:8777', '127.0.0.1.nip.io:8777', '[::1]:8777', '127.0.0.1',
])
def test_a_spoofed_host_is_refused_before_anything_else(monkeypatch, host):
    h, answers, calls = _serve(monkeypatch, [('Host', host), ('Authorization', 'Bearer ' + GOOD)])
    assert answers[0][0] == 403 and answers[0][1]['error'] == 'host_not_allowed'
    assert calls == []


def test_two_host_headers_are_refused(monkeypatch):
    h, answers, calls = _serve(monkeypatch, [('Host', HOST), ('Host', HOST),
                                             ('Authorization', 'Bearer ' + GOOD)])
    assert answers[0][1]['error'] == 'host_not_allowed' and calls == []


@pytest.mark.parametrize('method', ['POST', 'PUT', 'PATCH', 'DELETE'])
def test_a_state_changing_request_without_origin_is_a_non_browser_client(monkeypatch, method):
    h, answers, calls = _serve(monkeypatch, _auth_headers(), method=method)
    assert answers == [(200, {'ok': True})] and len(calls) == 1


@pytest.mark.parametrize('extra', [
    [('Origin', 'null')], [('Sec-Fetch-Site', 'cross-site')], [('Origin', 'http://localhost:8777')],
])
def test_a_browser_cross_site_state_change_is_refused(monkeypatch, extra):
    h, answers, calls = _serve(monkeypatch, _auth_headers(extra))
    assert answers[0][1]['error'] == 'cross_site' and calls == []


@pytest.mark.parametrize('query', ['?token=x', '?access_token=x', '?%74oken=x', '?token',
                                   '?access_token='])
def test_a_token_named_in_the_query_is_refused_before_auth(monkeypatch, query):
    h, answers, calls = _serve(monkeypatch, _auth_headers(), path='/v1/missions' + query)
    assert (answers[0][0], answers[0][1]['error']) == (401, 'token_in_url') and calls == []


@pytest.mark.parametrize('query', ['?Token=x', '?ACCESS_TOKEN=x'])
def test_a_case_variant_token_query_name_is_refused_too(monkeypatch, query):
    h, answers, calls = _serve(monkeypatch, _auth_headers(), path='/v1/missions' + query)
    assert (answers[0][0], answers[0][1].get('error')) == (401, 'token_in_url')


def test_a_refused_request_with_a_token_in_its_query_logs_no_token(monkeypatch):
    secret = 'dev_SECRETVALUEXYZ'
    seen = []

    class _Sink(logging.Handler):
        def emit(self, record):
            seen.append(record.getMessage())

    sink, old = _Sink(), server.log.level
    server.log.addHandler(sink)
    server.log.setLevel(logging.INFO)
    try:
        _serve(monkeypatch, [('Host', HOST), ('Authorization', 'Bearer ' + secret),
                             ('Content-Length', '0')], path='/v1/missions?token=' + secret)
    finally:
        server.log.removeHandler(sink)
        server.log.setLevel(old)
    assert seen and all(secret not in line and '?' not in line for line in seen)


# ── server: the Authorization header ──

def test_one_valid_authorization_header_is_accepted(monkeypatch):
    h, answers, calls = _serve(monkeypatch, _auth_headers())
    assert answers == [(200, {'ok': True})]


def test_one_bad_authorization_header_is_unauthenticated(monkeypatch):
    h, answers, calls = _serve(monkeypatch, [('Host', HOST), ('Authorization', 'Bearer dev_BAD')])
    assert answers[0][1]['error'] == 'unauthenticated' and calls == []


def test_a_bad_first_authorization_header_then_a_good_one_is_refused(monkeypatch):
    h, answers, calls = _serve(monkeypatch, [('Host', HOST), ('Authorization', 'Bearer dev_BAD'),
                                             ('Authorization', 'Bearer ' + GOOD)])
    assert answers[0][1]['error'] == 'unauthenticated' and calls == []


def test_a_good_first_authorization_header_then_a_bad_one_is_refused(monkeypatch):
    h, answers, calls = _serve(monkeypatch, [('Host', HOST), ('Authorization', 'Bearer ' + GOOD),
                                             ('Authorization', 'Bearer dev_BAD')])
    assert (answers[0][0], answers[0][1].get('error')) == (401, 'unauthenticated')


# ── server: request body framing and parsing ──

def test_a_body_exactly_at_the_limit_is_read(monkeypatch):
    body = b'{"p":"' + b'x' * (server.MAX_BODY - 8) + b'"}'
    assert len(body) == server.MAX_BODY
    h, answers, calls = _serve(monkeypatch, _auth_headers(body=body), body)
    assert answers[0][0] == 200 and len(calls) == 1


@pytest.mark.parametrize('body', [
    b'[]', b'null', b'"x"', b'1', b'\xff\xfe', b'\xef\xbb\xbf{}', b'{',
    pytest.param(b'[' * 5000, id='deep-nesting'),
])
def test_a_body_that_is_not_a_json_object_is_refused_400(monkeypatch, body):
    h, answers, calls = _serve(monkeypatch, _auth_headers(body=body), body)
    assert (answers[0][0], answers[0][1]['error']) == (400, 'invalid_request')
    assert calls == []


def test_transfer_encoding_alone_is_an_unreadable_length():
    h = object.__new__(server.Handler)
    h.headers = HTTPMessage()
    h.headers['Transfer-Encoding'] = 'chunked'
    assert h._length() is None


def test_a_chunked_request_is_refused_400_and_its_body_never_reaches_a_handler(monkeypatch):
    headers = [('Host', HOST), ('Authorization', 'Bearer ' + GOOD),
               ('Transfer-Encoding', 'chunked')]
    h, answers, calls = _serve(monkeypatch, headers, b'2\r\n{}\r\n0\r\n\r\n')
    assert (answers[0][0], answers[0][1]['error']) == (400, 'invalid_request')
    assert calls == []


# ── routes and static assets: traversal ──

@pytest.mark.parametrize('path', ['/v1/../../etc/passwd', '/v1/missions/../../etc'])
def test_a_traversal_path_matches_no_route(path):
    with pytest.raises(routes.Refused) as got:
        routes.match('GET', path)
    assert got.value.status == 404


@pytest.mark.parametrize('name', ['../secret.txt', '..\\secret.txt', '..%2fsecret.txt',
                                  'app.js/../../secret.txt', '/etc/passwd', 'C:\\secret.txt',
                                  'app.js::$DATA', ''])
def test_a_static_asset_name_outside_the_listing_is_404(tmp_path, name):
    static = tmp_path / 'static'
    (static / 'assets').mkdir(parents=True)
    (static / 'assets' / 'app.js').write_bytes(b'ok')
    (static / 'secret.txt').write_bytes(b'secret')
    with pytest.raises(routes.Refused) as got:
        server.Static(str(static)).asset(name)
    assert got.value.status == 404


def test_a_static_asset_name_in_other_case_follows_the_platform_case_rule(tmp_path):
    """Assets are matched by normcase (fyq375): where case folds, APP.JS is the listed
    app.js and is served under its stored spelling; where it does not, it is not listed."""
    static = tmp_path / 'static'
    (static / 'assets').mkdir(parents=True)
    (static / 'assets' / 'app.js').write_bytes(b'ok')
    if os.path.normcase('APP.JS') == 'APP.JS':
        with pytest.raises(routes.Refused) as got:
            server.Static(str(static)).asset('APP.JS')
        assert got.value.status == 404
    else:
        status, raw = server.Static(str(static)).asset('APP.JS')
        assert (status, raw.body) == (200, b'ok')


def test_a_listed_static_asset_is_served(tmp_path):
    static = tmp_path / 'static'
    (static / 'assets').mkdir(parents=True)
    (static / 'assets' / 'app.js').write_bytes(b'ok')
    status, raw = server.Static(str(static)).asset('app.js')
    assert status == 200 and raw.body == b'ok'


# ── presence: what this process observes, with a fake clock ──

NOW = 1000.0


@pytest.fixture
def clock(monkeypatch):
    monkeypatch.setattr(presence, 'time', SimpleNamespace(monotonic=lambda: NOW))


def _api(seen=None, conns=None):
    return SimpleNamespace(seen=seen or {},
                           sse=SimpleNamespace(connections=lambda d: (conns or {}).get(d, [])))


def test_a_revoked_device_is_revoked_even_with_an_open_stream(clock):
    api = _api(conns={'d1': ['stream']})
    assert presence.of(api, {'id': 'd1', 'state': 'REVOKED'}) == {
        'state': 'revoked', 'connections': 0, 'last_seen_at': None}


def test_an_open_stream_is_connected_and_counted(clock):
    api = _api(conns={'d1': ['a', 'b']})
    assert presence.of(api, {'id': 'd1', 'state': 'ACTIVE'})['state'] == 'connected'
    assert presence.of(api, {'id': 'd1', 'state': 'ACTIVE'})['connections'] == 2


def test_a_recent_request_without_a_stream_is_recent(clock):
    api = _api(seen={'d1': (NOW - 10, '2026-11-14T00:00:00.000Z')})
    got = presence.of(api, {'id': 'd1', 'state': 'ACTIVE'})
    assert got == {'state': 'recent', 'connections': 0, 'last_seen_at': '2026-11-14T00:00:00.000Z'}


def test_a_request_exactly_recent_s_old_is_no_longer_recent(clock):
    api = _api(seen={'d1': (NOW - presence.RECENT_S, 'iso')})
    assert presence.of(api, {'id': 'd1', 'state': 'ACTIVE'})['state'] == 'absent'


def test_a_stream_outranks_a_recent_request(clock):
    api = _api(seen={'d1': (NOW, 'iso')}, conns={'d1': ['a']})
    assert presence.of(api, {'id': 'd1', 'state': 'ACTIVE'})['state'] == 'connected'


def test_a_device_never_seen_is_absent_with_no_last_seen(clock):
    assert presence.of(_api(), {'id': 'd9', 'state': 'ACTIVE'}) == {
        'state': 'absent', 'connections': 0, 'last_seen_at': None}


# ── loopback_peer: the local-only predicate ──

@pytest.mark.parametrize('address, wanted', [
    (('127.0.0.1', 1), True), (('127.8.9.10', 1), True), (('::1', 1), True),
    (('::ffff:127.0.0.1', 1), False), (('10.0.0.5', 1), False), (('', 1), False),
])
def test_loopback_peer_accepts_loopback_addresses_only(address, wanted):
    assert auth.loopback_peer(address) is wanted


def test_loopback_peer_refuses_a_host_name_that_only_starts_like_an_address():
    assert auth.loopback_peer(('127.example.com', 1)) is False
