"""Round-two probes for claude_sessions/gateway.py and claude_sessions/failover.py (T-1985).

Round one already pins the target and key checks, the translation, the Host and
browser guard, the Content-Length refusals on the first-byte path, the upstream
request builder and the hop-by-hop names listed in _HOP_BY_HOP. This file probes
what those miss: a Transfer-Encoding body left unread on a keep-alive socket, a
duplicated Content-Length, Proxy-Authorization forwarded upstream, credential
text and control characters reaching log lines and response headers, the gateway
reading an unbounded request body, and the loopback-only bind.

Strict xfails name the defect and file:line in their reason. Each one rests on a
premise the sibling module or the module's own code already states (failover's
64 MB cap, failover's redact() on exception text, _HOP_BY_HOP).

Seams: handlers built with __new__ and fake headers, rfile, wfile and server;
urllib.request.urlopen, http.client.HTTPConnection and HTTPSConnection replaced
by functions that fail the test if called; failover.make_server, proxy_base.Server,
failover._daemon, config.provider_profile and ctypes.windll replaced where
serve_cli runs. Settings and the failover log are pinned under tmp_path. No socket
is bound and no process is spawned.
"""
import ctypes
import http.client
import io
import json
import urllib.error
import urllib.request
from types import SimpleNamespace

import pytest

from claude_sessions import config as _c
from claude_sessions import failover, gateway, proxy_base

FAKE_KEY = 'sk-probe0123456789abcdef'
CAP = 64 * 1024 * 1024
GW_PROF = {'id': 'p', 'name': 'Prof', 'api_key': FAKE_KEY, 'gateway_kind': 'openai-chat',
           'gateway_target_base_url': 'http://127.0.0.1:9/v1'}
FO_PROF = {'id': 'p', 'name': 'Prof', 'api_key': FAKE_KEY, 'base_url': 'http://127.0.0.1:9',
           'failover_models': ['b']}
GOOD = [('Host', '127.0.0.1:8000'), ('x-api-key', FAKE_KEY), ('Content-Type', 'application/json')]


class _Headers:
    def __init__(self, pairs):
        self._pairs = list(pairs)

    def get(self, name, default=None):
        for k, v in self._pairs:
            if k.lower() == name.lower():
                return v
        return default

    def get_all(self, name, default=None):
        vals = [v for k, v in self._pairs if k.lower() == name.lower()]
        return vals or default

    def items(self):
        return list(self._pairs)


class _Rfile:
    def __init__(self, data=b''):
        self._data = data
        self.reads = []

    def read(self, n=-1):
        self.reads.append(n)
        out = self._data[:n]
        self._data = self._data[len(out):]
        return out


class _FResp:
    def __init__(self, status, data=b'{}'):
        self.status = status
        self._data = data

    def read(self, n=-1):
        out = self._data[:n]
        self._data = self._data[len(out):]
        return out

    def getheader(self, name, default=None):
        return str(len(self._data)) if name.lower() == 'content-length' else default

    def getheaders(self):
        return [('Content-Type', 'application/json')]


class _FConn:
    sock = None

    def close(self):
        pass


def _req(cls, method, path, pairs, body=b'', port=8000):
    h = cls.__new__(cls)
    h.command, h.path, h.request_version = method, path, 'HTTP/1.1'
    h.requestline = '%s %s HTTP/1.1' % (method, path)
    h.headers = _Headers(pairs)
    h.rfile = _Rfile(body)
    h.wfile = io.BytesIO()
    h.server = SimpleNamespace(server_address=('127.0.0.1', port))
    h.client_address = ('127.0.0.1', 1)
    h.close_connection = False
    return h


def _status(h):
    raw = h.wfile.getvalue()
    return int(raw.split(b' ', 2)[1]) if raw else None


def _head_lines(h):
    return h.wfile.getvalue().split(b'\r\n\r\n', 1)[0].split(b'\r\n')


def _failover_handler(steps, body, models=('b',)):
    h = _req(failover._Handler, 'POST', '/v1/messages', GOOD, body)
    h._profile = lambda: dict(FO_PROF, failover_models=list(models))
    h._learn = lambda *a: None
    opened = []

    def _open(prof, body, timeout=None):
        opened.append(body)
        step = steps.pop(0)
        if isinstance(step, Exception):
            raise step
        return _FConn(), step

    h._open = _open
    h.opened = opened
    return h


def _log(tmp_path):
    p = tmp_path / 'failover.log'
    return p.read_text(encoding='utf-8') if p.exists() else ''


@pytest.fixture(autouse=True)
def _isolated(monkeypatch, tmp_path):
    monkeypatch.setattr(_c, 'settings_file', str(tmp_path / 'settings.json'))
    monkeypatch.setattr(_c, 'provider_profile', lambda pid, s=None: dict(GW_PROF))
    monkeypatch.setattr(gateway, '_marker_path', lambda: '/__marker__')
    monkeypatch.setattr(failover, '_marker_path', lambda: '/__marker__')
    monkeypatch.setattr(gateway, '_SERVING', '')
    monkeypatch.setattr(failover, '_SERVING', '')

    def no_network(*a, **k):
        raise AssertionError('network call attempted')

    monkeypatch.setattr(urllib.request, 'urlopen', no_network)
    monkeypatch.setattr(http.client, 'HTTPConnection', no_network)
    monkeypatch.setattr(http.client, 'HTTPSConnection', no_network)


def test_both_proxies_bind_only_the_loopback_address(monkeypatch):
    bound = []

    class _Rec:
        def __init__(self, addr, handler):
            bound.append(addr)

    monkeypatch.setattr(proxy_base, 'Server', _Rec)
    gateway.make_server(0)
    failover.make_server(0)
    assert bound == [('127.0.0.1', 0), ('127.0.0.1', 0)]


@pytest.mark.parametrize('extra', [
    [('Origin', 'null')],
    [('Sec-Fetch-Site', 'cross-site')],
    [('Host', '127.0.0.1:8000')],
])
def test_gateway_refuses_browser_and_duplicate_host_posts_before_any_upstream(monkeypatch, extra):
    seen = []
    monkeypatch.setattr(urllib.request, 'urlopen', lambda *a, **k: seen.append(a))
    h = _req(gateway._Handler, 'POST', '/v1/messages', GOOD + extra, b'{}')
    h.do_POST()
    assert _status(h) == 403
    assert seen == []


def test_failover_joins_cookies_and_replaces_client_credentials():
    h = _req(failover._Handler, 'POST', '/v1/messages', [
        ('Cookie', 'a=1'), ('Cookie', 'b=2'), ('Authorization', 'Bearer client'),
        ('Authorization', 'Bearer other'), ('x-api-key', 'client'),
        ('anthropic-version', '2023-06-01')])
    out = h._fwd_headers(4, {'api_key': FAKE_KEY})
    assert out['Cookie'] == 'a=1; b=2'
    assert out['Authorization'] == 'Bearer ' + FAKE_KEY
    assert out['x-api-key'] == FAKE_KEY
    assert out['Content-Length'] == '4' and out['anthropic-version'] == '2023-06-01'


def test_failover_keeps_a_model_name_out_of_the_upstream_url(monkeypatch):
    opened = []

    class _Conn(_FConn):
        def __init__(self, host, port=None, timeout=None):
            pass

        def request(self, method, url, body=None, headers=None):
            opened.append((url, json.loads(body)['model']))

        def getresponse(self):
            return _FResp(200)

    monkeypatch.setattr(http.client, 'HTTPConnection', _Conn)
    odd = 'a/../x?y#z %0d'
    payload = json.dumps({'model': odd}).encode()
    h = _req(failover._Handler, 'POST', '/v1/messages',
             GOOD + [('Content-Length', str(len(payload)))], payload)
    h._profile = lambda: dict(FO_PROF, failover_models=['b'])
    h._learn = lambda *a: None
    h.do_POST()
    assert opened == [('/v1/messages', odd)]


def test_gateway_relays_no_upstream_error_body_only_the_reason(monkeypatch):
    def refused(req, timeout=None):
        raise urllib.error.HTTPError(req.full_url, 500, 'Boom', {},
                                     io.BytesIO(b'bad\r\n\x1b[2J ' + FAKE_KEY.encode()))

    monkeypatch.setattr(urllib.request, 'urlopen', refused)
    h = _req(gateway._Handler, 'POST', '/v1/messages', GOOD, b'{}')
    h._once({'model': 'm', 'messages': []}, dict(GW_PROF))
    out = h.wfile.getvalue()
    assert _status(h) == 502
    assert b'\x1b' not in out and FAKE_KEY.encode() not in out


@pytest.mark.xfail(strict=True, reason=(
    "gateway.py:493-501 reads Content-Length only and never sets close_connection for "
    "a chunked body, so the unread chunks are parsed as the next request on the "
    "HTTP/1.1 socket; deny() in proxy_base.py:338-339 closes it in the same case"))
def test_gateway_transfer_encoding_body_leaves_a_keep_alive_socket_it_cannot_drain():
    chunked = b'7\r\n{"a":1}\r\n0\r\n\r\n'
    h = _req(gateway._Handler, 'POST', '/v1/messages/count_tokens',
             GOOD + [('Transfer-Encoding', 'chunked')], chunked)
    h.do_POST()
    assert h.close_connection is True


@pytest.mark.xfail(strict=True, reason=(
    "failover.py:381-398 do_POST reads Content-Length only; with Transfer-Encoding: "
    "chunked and no length the chunked body stays unread and the keep-alive socket "
    "is reused, unlike deny() in proxy_base.py:338-339 which closes it"))
def test_failover_transfer_encoding_body_leaves_a_keep_alive_socket_it_cannot_drain():
    chunked = b'7\r\n{"a":1}\r\n0\r\n\r\n'
    h = _req(failover._Handler, 'POST', '/v1/models',
             GOOD + [('Transfer-Encoding', 'chunked')], chunked)
    h._profile = lambda: dict(FO_PROF)
    passed = []
    h._passthrough = lambda body: passed.append(body)
    h.do_POST()
    assert h.close_connection is True


@pytest.mark.xfail(strict=True, reason=(
    "gateway.py:493 int(self.headers.get('Content-Length')) takes the first of two "
    "Content-Length headers and ignores the second; RFC 9110 requires a 400 for "
    "differing duplicates, which failover.py refuses only for non-numeric values"))
def test_gateway_refuses_duplicate_content_length_headers_with_different_values():
    h = _req(gateway._Handler, 'POST', '/v1/messages/count_tokens',
             GOOD + [('Content-Length', '7'), ('Content-Length', '70')], b'{"a":1}')
    h.do_POST()
    assert _status(h) == 400


@pytest.mark.xfail(strict=True, reason=(
    "failover.py:381 int(self.headers.get('Content-Length')) takes the first of two "
    "differing Content-Length headers and forwards a body of that length, leaving the "
    "rest on the keep-alive socket"))
def test_failover_refuses_duplicate_content_length_headers_with_different_values():
    h = _req(failover._Handler, 'POST', '/v1/messages',
             GOOD + [('Content-Length', '7'), ('Content-Length', '70')], b'{"m":1}')
    h._profile = lambda: dict(FO_PROF)
    passed = []
    h._passthrough = lambda body: passed.append(body)
    h.do_POST()
    assert _status(h) == 400 and passed == []


@pytest.mark.xfail(strict=True, reason=(
    "failover.py:88-92 _HOP_BY_HOP omits 'proxy-authorization', so a client's "
    "Proxy-Authorization credential is forwarded to the upstream alongside the "
    "profile key"))
def test_failover_does_not_forward_client_proxy_authorization():
    h = _req(failover._Handler, 'POST', '/v1/messages', [
        ('Proxy-Authorization', 'Basic ZmFrZTpwcm94eQ=='), ('anthropic-version', '2023-06-01')])
    out = h._fwd_headers(0, {'api_key': FAKE_KEY})
    assert 'proxy-authorization' not in {k.lower() for k in out}


@pytest.mark.xfail(strict=True, reason=(
    "failover.py:340 writes 'UNREACHABLE %s' % e to the console and failover.log "
    "without redact(), while the client body at failover.py:343 is redacted"))
def test_failover_unreachable_log_line_redacts_exception_text(tmp_path, capsys):
    h = _req(failover._Handler, 'POST', '/v1/messages', GOOD, b'{}')
    h._profile = lambda: dict(FO_PROF)

    def _open(prof, body, timeout=None):
        raise OSError('dial failed with key ' + FAKE_KEY)

    h._open = _open
    h._passthrough(b'{}')
    assert FAKE_KEY not in _log(tmp_path)
    assert FAKE_KEY not in capsys.readouterr().out


@pytest.mark.xfail(strict=True, reason=(
    "gateway.py:549 (and :557) build the 502 message from str(e) without redact(), "
    "unlike failover.py:343 which redacts the same kind of exception text"))
def test_gateway_upstream_error_message_redacts_exception_text(monkeypatch):
    def refused(req, timeout=None):
        raise OSError('dial failed with key ' + FAKE_KEY)

    monkeypatch.setattr(urllib.request, 'urlopen', refused)
    h = _req(gateway._Handler, 'POST', '/v1/messages', GOOD, b'{}')
    h._once({'model': 'm', 'messages': []}, dict(GW_PROF))
    assert FAKE_KEY not in h.wfile.getvalue().decode('utf-8', 'replace')


@pytest.mark.xfail(strict=True, reason=(
    "failover.py:212 prints provider_upstream(prof) raw, and config.provider_upstream "
    "returns base_url unstripped, so a userinfo password reaches the console and "
    "failover.log; gateway.py:447 strips it with _without_userinfo"))
def test_failover_banner_does_not_print_upstream_userinfo(monkeypatch, tmp_path, capsys):
    prof = {'id': 'p', 'name': 'Prof', 'api_key': FAKE_KEY, 'failover_models': ['b'],
            'base_url': 'http://user:%s@127.0.0.1:9/' % FAKE_KEY}
    monkeypatch.setattr(_c, 'provider_profile', lambda pid, s=None: prof)
    monkeypatch.setattr(failover, '_daemon', lambda p: SimpleNamespace(
        write_lock=lambda port: None, clear_lock=lambda: None))

    class _Srv:
        label = 'failover'

        def serve_forever(self):
            raise KeyboardInterrupt

    monkeypatch.setattr(failover, 'make_server', lambda port=0: _Srv())
    monkeypatch.setattr(ctypes, 'windll', SimpleNamespace(
        kernel32=SimpleNamespace(SetConsoleTitleW=lambda t: None)), raising=False)
    assert failover.serve_cli(0, 'p') == 0
    assert FAKE_KEY not in capsys.readouterr().out
    assert FAKE_KEY not in _log(tmp_path)


@pytest.mark.xfail(strict=True, reason=(
    "failover.py:357-360 _note writes str(model) and the upstream error text from "
    "_brief (failover.py:447-448, 481) unsanitised, so a CR, LF or ESC in an upstream "
    "error body splits or forges failover.log lines"))
def test_failover_log_line_for_an_upstream_error_body_is_not_forgeable(tmp_path):
    body = json.dumps({'error': {'message': 'bad\r\nFORGED\x1b[2J'}}).encode('utf-8')
    h = _failover_handler([_FResp(500, body), _FResp(200)], b'{"model":"a"}')
    h._relay = lambda resp, conn, extra: None
    h._failover(b'{"model":"a"}')
    assert '\x1b' not in _log(tmp_path)
    assert _log(tmp_path).count('\n') == 2


@pytest.mark.xfail(strict=True, reason=(
    "failover.py:433 and :448 pass the client-supplied model to _note "
    "(failover.py:357-360) unsanitised, so a CR or LF in the model field forges a "
    "failover.log line"))
def test_failover_log_line_for_a_model_name_with_a_line_break_is_not_forgeable(tmp_path):
    body = json.dumps({'model': 'x\r\nFORGED'}).encode('utf-8')
    h = _failover_handler([OSError('refused'), _FResp(200)], body)
    h._relay = lambda resp, conn, extra: None
    h._failover(body)
    assert _log(tmp_path).count('\n') == 2


@pytest.mark.xfail(strict=True, reason=(
    "failover.py:458 puts the client-supplied first model into the X-Archeus-Model "
    "response header with no CR/LF check, so a model name with CRLF injects a "
    "response header"))
def test_failover_model_name_cannot_inject_a_response_header(tmp_path):
    body = json.dumps({'model': 'x\r\nX-Injected: yes'}).encode('utf-8')
    h = _failover_handler([_FResp(200)], body)
    h._failover(body)
    assert not any(line.startswith(b'X-Injected') for line in _head_lines(h))


@pytest.mark.xfail(strict=True, reason=(
    "gateway.py:493-501 hands rfile.read() the Content-Length unchanged, so a huge "
    "value asks for an unbounded read; failover.py:46 and :389 refuse bodies over "
    "64 MB with a 413 before reading"))
def test_gateway_reads_no_more_than_the_failover_body_cap():
    h = _req(gateway._Handler, 'POST', '/v1/messages/count_tokens',
             GOOD + [('Content-Length', str(10 ** 12))], b'{"a":1}')
    h.do_POST()
    assert h.rfile.reads and max(h.rfile.reads) <= CAP
