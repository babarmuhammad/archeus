"""Gateway branches no existing gateway test pins (card T-1843, Haiku probe).

Source slice: claude_sessions/gateway.py, the target and key checks, the upstream
request builder, the serve_cli refusals and the relay error paths, plus the port
derivation it leans on in claude_sessions/config.py (gateway_port_of, line 661).
Existing coverage (tests/test_gateway.py, test_gaps8_gateway_a/b,
test_gaps13/20_gateway_a, test_netsafe.py) is not repeated: the do_POST routing,
the translation functions and the anthropic denylist for the three named hosts
are already pinned there.

Strict xfails name the defect and file:line in their reason. Each one is a
premise the module states in its own docstrings or comments, and no existing
test pins the current behaviour on purpose (checked by grep of tests/).

Every seam is faked: urllib.request.urlopen, gateway._daemon, gateway.make_server,
gateway._emit and gateway._c.provider_profile. No socket is bound and no
process is spawned.
"""
import io
import json
import urllib.error
import urllib.request
from types import SimpleNamespace

import pytest

from claude_sessions import config as _c
from claude_sessions import gateway


class _Resp:
    def __init__(self, data):
        self.data = data
        self.lines = data.splitlines(True)
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False

    def __iter__(self):
        return iter(self.lines)

    def read(self):
        return self.data

    def close(self):
        self.closed = True


def _handler(headers=None):
    h = gateway._Handler.__new__(gateway._Handler)
    h.headers = headers or {}
    h.wfile = io.BytesIO()
    h.statuses = []
    h.sent_headers = []
    h.send_response = h.statuses.append
    h.send_header = lambda k, v: h.sent_headers.append((k, v))
    h.end_headers = lambda: None
    return h


def _body(h):
    raw = h.wfile.getvalue()
    return json.loads(raw) if raw else None


def _capture_urlopen(monkeypatch, reply=b'{}'):
    seen = []

    def fake(req, timeout=None):
        seen.append((req, timeout))
        return _Resp(reply)

    monkeypatch.setattr(urllib.request, 'urlopen', fake)
    return seen


PROF = {'id': 'p1', 'gateway_target_base_url': 'https://models.example.test/v1',
        'gateway_target_api_key': 'PROFILE-KEY'}


# ── target validation (gateway.py:95-104) ─────────────────────

@pytest.mark.parametrize('url', [
    'http://127.0.0.1:1234/v1',
    'https://models.example.test:8443/v1',
    'https://evil.example/api.anthropic.com',
    'https://anthropic.com.evil.example/v1',
])
def test_a_non_anthropic_target_is_accepted(url):
    """gateway.py:98-104: only the host decides. A denylist name in the PATH or
    as a prefix of a longer host is not a match, so these stay usable."""
    assert gateway.target_error(url) == ''


@pytest.mark.parametrize('url', [
    'https://API.Anthropic.COM/v1',
    'https://api.anthropic.com:443/v1',
    'https://www.anthropic.com',
    'https://claude.ai/x',
])
def test_the_denylist_is_case_and_port_insensitive(url):
    """gateway.py:98 lowers the host and urlsplit strips the port, so case and an
    explicit default port do not slip past the denylist."""
    assert 'refusing' in gateway.target_error(url)


def test_userinfo_is_not_echoed_when_the_host_is_refused():
    """gateway.py:102-103: the refusal names the host only. A userinfo password
    in the configured URL must not come back in the message."""
    msg = gateway.target_error('https://svc:SYNTH-PASS-001@api.anthropic.com/v1')
    assert 'refusing to target api.anthropic.com' in msg
    assert 'SYNTH-PASS-001' not in msg


@pytest.mark.parametrize('url', ['file:///etc/hosts', 'not a url', None])
def test_a_url_without_a_host_is_the_no_target_refusal(url):
    """gateway.py:98-100: no hostname at all is the 'no gateway target' refusal,
    not a usable target."""
    assert gateway.target_error(url) == 'no gateway target configured'


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: gateway.py:101 the denylist misses the bare '
                          'anthropic.com domain (only .anthropic.com suffixes match)')
def test_bare_anthropic_domain_is_refused():
    assert 'refusing' in gateway.target_error('https://anthropic.com/v1')


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: gateway.py:98-101 a trailing-dot FQDN '
                          '(api.anthropic.com.) resolves to the same host but is '
                          'not in _FORBIDDEN_HOSTS and does not end with .anthropic.com')
def test_a_trailing_dot_fqdn_is_refused():
    assert 'refusing' in gateway.target_error('https://api.anthropic.com./v1')


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: gateway.py:101 only the exact host claude.ai is '
                          'denied; a subdomain such as sub.claude.ai is accepted')
def test_a_claude_ai_subdomain_is_refused():
    assert 'refusing' in gateway.target_error('https://sub.claude.ai/v1')


@pytest.mark.xfail(strict=True, raises=(AttributeError, TypeError),
                   reason='defect: gateway.py:98 a non-string gateway_target_base_url '
                          'from a hand-edited config raises instead of returning a refusal')
def test_a_non_string_target_is_a_refusal_not_a_crash():
    assert gateway.target_error(5) != ''


# ── ensure_running / stop_running delegation (gateway.py:107-120) ─────

class _Daemon:
    def __init__(self):
        self.ensure_calls = []
        self.stopped = 0

    def ensure(self, port, quiet=False, on_ready=None, extra_args=None):
        self.ensure_calls.append({'port': port, 'quiet': quiet,
                                  'on_ready': on_ready, 'extra_args': extra_args})
        return True, 'ready'

    def stop(self):
        self.stopped += 1
        return 'stopped'


def test_ensure_running_hands_the_derived_port_and_profile_id_to_the_daemon(monkeypatch):
    """gateway.py:113-116: port is gateway_port_of (failover port + 1), quiet
    follows failover_quiet, extra_args pins the profile id, and on_ready reports
    the base URL."""
    d = _Daemon()
    monkeypatch.setattr(gateway, '_daemon', lambda prof: d)
    prof = dict(PROF, port=9000, failover_quiet=True)
    assert gateway.ensure_running(prof) == (True, 'ready')
    call = d.ensure_calls[0]
    assert call['port'] == 9001
    assert call['quiet'] is True
    assert call['extra_args'] == ['p1']
    assert call['on_ready']() == 'http://127.0.0.1:9001'


def test_a_refused_target_never_reaches_the_daemon(monkeypatch):
    """gateway.py:110-112: the target check runs before any daemon call, so a
    refused profile neither spawns nor touches a lock file."""
    def boom(prof):
        raise AssertionError('daemon must not be touched')

    monkeypatch.setattr(gateway, '_daemon', boom)
    ok, msg = gateway.ensure_running({'id': 'p', 'gateway_target_base_url': 'https://api.anthropic.com'})
    assert ok is False and 'refusing' in msg
    ok, msg = gateway.ensure_running({'id': 'p', 'gateway_target_base_url': None})
    assert ok is False and msg == 'no gateway target configured'


def test_stop_running_returns_the_daemon_stop_result(monkeypatch):
    """gateway.py:119-120: stop is a pure pass-through to the daemon."""
    d = _Daemon()
    monkeypatch.setattr(gateway, '_daemon', lambda prof: d)
    assert gateway.stop_running(PROF) == 'stopped'
    assert d.stopped == 1


@pytest.mark.xfail(strict=True, raises=AttributeError,
               reason='defect: gateway.py:110 a non-dict profile (a bare string or list '
                      'in a hand-edited config) raises AttributeError at prof.get '
                      'instead of returning (False, reason)')
def test_a_non_dict_profile_is_a_refusal_not_a_crash(monkeypatch):
    monkeypatch.setattr(gateway, '_daemon', lambda prof: _Daemon())
    ok, msg = gateway.ensure_running('not-a-profile')
    assert ok is False


# ── base URL and port derivation (gateway.py:91-92, config.py:661-665) ───

def test_base_url_is_loopback_at_the_derived_port():
    """gateway.py:91-92: base_url is always 127.0.0.1 at gateway_port_of(prof)."""
    assert gateway.base_url({}) == 'http://127.0.0.1:%d' % _c.gateway_port_of({})
    assert gateway.base_url(None) == gateway.base_url({})
    assert gateway.base_url({'port': 8100}) == 'http://127.0.0.1:8101'


def test_a_string_port_is_read_as_its_integer():
    """config.py:665 int() on a stored string port; gateway.py:92 formats it."""
    assert gateway.base_url({'port': '8100'}) == 'http://127.0.0.1:8101'


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: config.py:665 a negative stored port is accepted, '
                          'giving 127.0.0.1:-4 instead of the default port')
def test_a_negative_port_falls_back_to_the_default():
    assert gateway.base_url({'port': -5}) == gateway.base_url({})


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: config.py:665 a bool port is read as the integer '
                          '1 (port 2 after +1), not refused or defaulted')
def test_a_boolean_port_falls_back_to_the_default():
    assert gateway.base_url({'port': True}) == gateway.base_url({})


# ── serve_cli refusals and binding (gateway.py:414-445) ───────────────

class _FakeSrv:
    def serve_forever(self):
        raise KeyboardInterrupt


class _FakeLock:
    def __init__(self, events):
        self.events = events

    def write_lock(self, port):
        self.events.append(('lock', port))

    def clear_lock(self):
        self.events.append(('clear',))


@pytest.fixture
def serve(monkeypatch):
    env = SimpleNamespace(lines=[], events=[], bound=[], profiles={})
    monkeypatch.setattr(gateway, '_emit', env.lines.append)
    monkeypatch.setattr(gateway, '_SERVING', '')
    monkeypatch.setattr(gateway, '_daemon', lambda prof: _FakeLock(env.events))
    monkeypatch.setattr(gateway._c, 'provider_profile', lambda pid: env.profiles.get(pid))

    def fake_make_server(port):
        env.bound.append(port)
        return _FakeSrv()

    monkeypatch.setattr(gateway, 'make_server', fake_make_server)
    env.profiles['p1'] = {'id': 'p1', 'name': 'Local', 'port': 9000,
                          'gateway_target_base_url': 'https://models.example.test/v1'}
    return env


def test_an_unknown_profile_binds_nothing(serve):
    """gateway.py:419-423: a missing profile is a refusal, never a fallback."""
    assert gateway.serve_cli(8100, 'nope') == 1
    assert serve.bound == [] and serve.events == []
    assert 'refusing to start' in serve.lines[0]


def test_a_refused_target_binds_nothing(serve):
    """gateway.py:426-429: target refusal is checked before the port is bound."""
    serve.profiles['p2'] = {'id': 'p2', 'gateway_target_base_url': 'https://api.anthropic.com/v1'}
    assert gateway.serve_cli(8100, 'p2') == 1
    assert serve.bound == [] and serve.events == []
    assert 'refusing to target api.anthropic.com' in serve.lines[0]


def test_a_bind_failure_returns_one_and_writes_no_lock(serve, monkeypatch):
    """gateway.py:430-434: a make_server exception is a refusal with the port in
    the message, and no lock file is written."""
    def busy(port):
        raise OSError('address in use')

    monkeypatch.setattr(gateway, 'make_server', busy)
    assert gateway.serve_cli(8105, 'p1') == 1
    assert serve.events == []
    assert serve.lines == ['archeus gateway: cannot bind port 8105: address in use']


def test_a_string_port_is_bound_as_an_integer_and_locked(serve):
    """gateway.py:425 int() on the argv port; the lock records the same port."""
    assert gateway.serve_cli('8105', 'p1') == 0
    assert serve.bound == [8105]
    assert ('lock', 8105) in serve.events
    assert serve.events[-1] == ('clear',)


def test_an_empty_port_uses_the_profile_port(serve):
    """gateway.py:425 `port or` treats an empty argv port as unset and uses
    gateway_port_of(prof), which is 9000 + 1 here."""
    assert gateway.serve_cli(None, 'p1') == 0
    assert serve.bound == [9001]


@pytest.mark.xfail(strict=True, raises=ValueError,
                   reason='defect: gateway.py:425 a non-numeric port raises ValueError '
                          'outside the try block, instead of the refusal-and-return-1 '
                          'every other serve_cli branch uses')
def test_a_non_numeric_port_is_a_refusal_not_a_crash(serve):
    assert gateway.serve_cli('abc', 'p1') == 1
    assert serve.bound == []


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: gateway.py:438 the startup banner prints the full '
                          'target URL, so a userinfo password in '
                          'gateway_target_base_url is written to stdout')
def test_the_banner_does_not_echo_a_userinfo_password(serve):
    serve.profiles['p1']['gateway_target_base_url'] = 'https://svc:SYNTH-PASS-002@models.example.test/v1'
    assert gateway.serve_cli(8101, 'p1') == 0
    assert 'SYNTH-PASS-002' not in '\n'.join(serve.lines)


# ── upstream request (gateway.py:522-530) ─────────────────────

def test_the_upstream_request_carries_only_the_profile_key_and_json_headers(monkeypatch):
    """gateway.py:523-529: the client's headers are never read, so its Authorization,
    Host and hop-by-hop headers do not travel; the profile key is the one
    Authorization, set once; Host is left to urllib."""
    seen = _capture_urlopen(monkeypatch)
    h = _handler(headers={'Authorization': 'Bearer CLIENT-TOKEN', 'Host': 'attacker.example',
                          'Connection': 'keep-alive', 'X-Hop': '1'})
    h._upstream_call({'model': 'm', 'messages': [{'role': 'user', 'content': 'hi'}]}, PROF)
    req, timeout = seen[0]
    assert req.get_method() == 'POST'
    assert req.full_url == 'https://models.example.test/v1/chat/completions'
    assert timeout == gateway._CONNECT_TIMEOUT
    headers = {k.lower(): v for k, v in req.header_items()}
    assert headers == {'content-type': 'application/json', 'authorization': 'Bearer PROFILE-KEY'}
    assert json.loads(req.data)['model'] == 'm'


def test_no_profile_key_means_no_authorization_header(monkeypatch):
    """gateway.py:527-529: an empty key adds no Authorization header at all, and
    the client's token is still not forwarded in its place."""
    seen = _capture_urlopen(monkeypatch)
    h = _handler(headers={'Authorization': 'Bearer CLIENT-TOKEN'})
    prof = {'gateway_target_base_url': 'http://localhost:1234/v1', 'gateway_target_api_key': ''}
    h._upstream_call({'model': 'm', 'messages': []}, prof)
    headers = {k.lower(): v for k, v in seen[0][0].header_items()}
    assert 'authorization' not in headers
    assert 'CLIENT-TOKEN' not in json.dumps(headers)


def test_a_trailing_slash_on_the_base_is_not_doubled(monkeypatch):
    """gateway.py:523 rstrip('/') before the path join."""
    seen = _capture_urlopen(monkeypatch)
    prof = dict(PROF, gateway_target_base_url='https://models.example.test/v1/')
    _handler()._upstream_call({'model': 'm', 'messages': []}, prof)
    assert seen[0][0].full_url == 'https://models.example.test/v1/chat/completions'


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: gateway.py:523 the path is appended after any query '
                          'or fragment in the base URL, so an Azure-style '
                          'https://host/v1?api-version=x base sends to ...?api-version=x/chat/completions')
def test_a_query_in_the_base_keeps_the_path_before_it(monkeypatch):
    seen = _capture_urlopen(monkeypatch)
    prof = dict(PROF, gateway_target_base_url='https://models.example.test/v1?api-version=2')
    _handler()._upstream_call({'model': 'm', 'messages': []}, prof)
    assert seen[0][0].full_url == 'https://models.example.test/v1/chat/completions?api-version=2'


# ── relay and error paths (gateway.py:522-599) ────────────────

def test_an_upstream_error_before_any_byte_is_a_502_with_no_200(monkeypatch):
    """gateway.py:543-546: a failed upstream call on the stream path answers 502
    and never sends the 200 stream headers."""
    def boom(self, body, prof):
        raise OSError('no route')

    monkeypatch.setattr(gateway._Handler, '_upstream_call', boom)
    h = _handler()
    h._stream({'model': 'm', 'stream': True}, PROF)
    assert h.statuses == [502]
    assert _body(h)['error'] == {'type': 'api_error', 'message': 'gateway upstream: no route'}


def test_a_stream_is_relayed_with_connection_close_and_the_response_closed(monkeypatch):
    """gateway.py:547-599: the 200 stream carries Connection: close, the translated
    events end with message_stop, and the upstream response is closed."""
    resp = _Resp(b'data: {"choices":[{"delta":{"content":"hi"},"finish_reason":"stop"}]}\n\n'
                 b'data: [DONE]\n\n')
    monkeypatch.setattr(gateway._Handler, '_upstream_call', lambda self, body, prof: resp)
    h = _handler()
    h._stream({'model': 'm', 'stream': True}, PROF)
    assert h.statuses == [200]
    assert ('Connection', 'close') in h.sent_headers
    assert ('Content-Type', 'text/event-stream') in h.sent_headers
    out = h.wfile.getvalue()
    assert b'"text":"hi"' in out
    assert out.endswith(b'event: message_stop\ndata: {"type":"message_stop"}\n\n')
    assert resp.closed


def test_a_relay_failure_is_logged_and_the_response_is_still_closed(monkeypatch):
    """gateway.py:592-598: a read error mid-stream is logged with its message and
    the upstream response is closed in the finally block."""
    class _Broken(_Resp):
        def __iter__(self):
            raise OSError('upstream reset')

    lines = []
    monkeypatch.setattr(gateway, '_emit', lines.append)
    resp = _Broken(b'')
    monkeypatch.setattr(gateway._Handler, '_upstream_call', lambda self, body, prof: resp)
    h = _handler()
    h._stream({'model': 'm', 'stream': True}, PROF)
    assert h.statuses == [200]
    assert lines == ['gateway: stream failed: upstream reset']
    assert resp.closed


def test_an_upstream_http_error_body_carries_its_reason_not_the_key(monkeypatch):
    """gateway.py:535-538: the 502 message is the exception text; it names the
    status but the profile key is not in it."""
    def refused(req, timeout=None):
        raise urllib.error.HTTPError(req.full_url, 401, 'Unauthorized', {}, None)

    monkeypatch.setattr(urllib.request, 'urlopen', refused)
    h = _handler()
    h._once({'model': 'm', 'messages': []}, PROF)
    assert h.statuses == [502]
    message = _body(h)['error']['message']
    assert 'HTTP Error 401' in message
    assert 'PROFILE-KEY' not in json.dumps(_body(h))


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason='defect: gateway.py:539 to_anthropic_response runs outside the '
                          'try at 534-538, so a non-object upstream JSON raises out of '
                          '_once instead of answering the 502 the rest of the path uses')
def test_a_non_object_upstream_reply_is_a_502(monkeypatch):
    _capture_urlopen(monkeypatch, reply=b'[1, 2]')
    h = _handler()
    h._once({'model': 'm', 'messages': []}, PROF)
    assert h.statuses == [502]


# ── loose helpers (gateway.py:276-287) ────────────────────────

def test_loads_or_empty_keeps_objects_and_wraps_other_json():
    """gateway.py:281-287: a dict passes through by identity, a list or scalar is
    wrapped under 'value', and a malformed or non-string argument becomes {}."""
    d = {'a': 1}
    assert gateway._loads_or_empty(d) is d
    assert gateway._loads_or_empty('[1, 2]') == {'value': [1, 2]}
    assert gateway._loads_or_empty('null') == {'value': None}
    assert gateway._loads_or_empty('{"x": 2}') == {'x': 2}
    assert gateway._loads_or_empty('{broken') == {}
    assert gateway._loads_or_empty('') == {}
    assert gateway._loads_or_empty(5) == {}
