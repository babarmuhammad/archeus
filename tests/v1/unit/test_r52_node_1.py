"""archeus/node/broker_bridge.py (request framing, relay), archeus/node/broker.py (grants,
destination, credential and key scrub, limits) and archeus/node/staging.py (containment,
verification, stage build). Every OS-native call is faked: the listener, the pipe, the
upstream connection, the name resolver, the clock and the runtime folder (under pytest's
tmp_path, never a real install). A strict xfail marks a real defect; nothing is fixed here."""

import io
import os
import sys
import threading
import time
from types import SimpleNamespace

import pytest

from archeus.infra import paths
from archeus.node import broker, staging
from archeus.node import broker_bridge as wire

KEY = 'sk-' + 'ant-' + 'api03-' + 'K' * 24
FOREIGN = 'sk-' + 'ant-' + 'oat01-' + 'Z' * 16
TOKEN_CHARS = 'a' * 20


def _head(*lines):
    return ('\r\n'.join(lines) + '\r\n\r\n').encode('latin-1')


class Trickle:
    """A stream whose body reads come back seven bytes at a time."""

    def __init__(self, data):
        self._f = io.BytesIO(data)

    def readline(self, n):
        return self._f.readline(n)

    def read(self, n):
        return self._f.read(min(n, 7))


def _framed(line, extra=()):
    return _head(line, *extra)


# ── broker_bridge: request framing ──


def test_a_head_of_exactly_the_byte_ceiling_is_read_and_one_byte_more_is_refused():
    head = _head('GET / HTTP/1.1', 'X: ' + 'a' * 10)
    assert wire.read_request(io.BytesIO(head), max_header_bytes=len(head)).target == '/'
    with pytest.raises(wire.BadRequest):
        wire.read_request(io.BytesIO(head), max_header_bytes=len(head) - 1)


def test_a_bare_newline_line_ending_is_refused():
    with pytest.raises(wire.BadRequest):
        wire.read_request(io.BytesIO(b'GET / HTTP/1.1\nHost: x\r\n\r\n'))


def test_a_bare_carriage_return_inside_a_header_value_is_refused():
    with pytest.raises(wire.BadRequest):
        wire.read_request(io.BytesIO(_framed('GET / HTTP/1.1', ['X: a\rb'])))


def test_a_folded_header_line_is_refused():
    with pytest.raises(wire.BadRequest):
        wire.read_request(io.BytesIO(_framed('GET / HTTP/1.1', ['X: a', ' continued'])))


def test_a_header_name_with_a_space_before_the_colon_is_refused():
    with pytest.raises(wire.BadRequest):
        wire.read_request(io.BytesIO(_framed('GET / HTTP/1.1', ['X : a'])))


def test_the_header_count_ceiling_admits_its_last_header_and_refuses_the_next():
    two = _framed('GET / HTTP/1.1', ['A: 1', 'B: 2'])
    assert len(wire.read_request(io.BytesIO(two), max_headers=2).headers) == 2
    three = _framed('GET / HTTP/1.1', ['A: 1', 'B: 2', 'C: 3'])
    with pytest.raises(wire.BadRequest):
        wire.read_request(io.BytesIO(three), max_headers=2)


@pytest.mark.parametrize('extra', [
    ['Host: a.invalid', 'Host: b.invalid'],
    ['Authorization: Bearer x', 'authorization: Bearer y'],
    ['Content-Length: 0', 'Content-Length: 0'],
    ['Transfer-Encoding: chunked'],
    ['Upgrade: websocket'],
], ids=['host', 'authorization', 'content-length', 'transfer-encoding', 'upgrade'])
def test_a_repeated_single_header_or_a_framing_header_is_refused(extra):
    with pytest.raises(wire.BadRequest):
        wire.read_request(io.BytesIO(_framed('GET / HTTP/1.1', extra)))


@pytest.mark.parametrize('length', ['+5', '5 5', '1234567890123'],
                         ids=['sign', 'inner-space', 'thirteen-digits'])
def test_a_content_length_that_is_not_plain_digits_is_refused(length):
    raw = _framed('POST /v1/messages HTTP/1.1', ['Content-Length: ' + length]) + b'12345'
    with pytest.raises(wire.BadRequest):
        wire.read_request(io.BytesIO(raw))


def test_a_post_without_a_content_length_is_refused():
    with pytest.raises(wire.BadRequest):
        wire.read_request(io.BytesIO(_framed('POST /v1/messages HTTP/1.1')))


def test_a_body_over_the_admitted_size_is_413_and_its_bytes_are_never_read():
    head = _framed('POST /v1/messages HTTP/1.1', ['Content-Length: 100'])
    f = io.BytesIO(head + b'B' * 100)
    with pytest.raises(wire.TooLarge) as err:
        wire.read_request(f, admit=lambda req: 10)
    assert err.value.status == 413
    assert f.read() == b'B' * 100


def test_a_refusal_by_admit_is_raised_before_the_body_is_read():
    head = _framed('POST /v1/messages HTTP/1.1', ['Content-Length: 4'])
    f = io.BytesIO(head + b'BBBB')

    def refuse(req):
        raise wire.Unauthorized('only the execution broker token is admitted here')
    with pytest.raises(wire.Unauthorized):
        wire.read_request(f, admit=refuse)
    assert f.read() == b'BBBB'


def test_a_body_that_ends_early_is_refused():
    head = _framed('POST /v1/messages HTTP/1.1', ['Content-Length: 10'])
    with pytest.raises(wire.BadRequest):
        wire.read_request(io.BytesIO(head + b'short'))


def test_a_body_larger_than_one_read_chunk_arrives_whole_from_short_reads():
    body = bytes(range(256)) * 800
    head = _framed('POST /v1/messages HTTP/1.1', ['Content-Length: %d' % len(body)])
    got = wire.read_request(Trickle(head + body))
    assert got.body == body


@pytest.mark.parametrize('line', [
    'GET //x HTTP/1.1',
    'GET /a/../b HTTP/1.1',
    'GET /a%2fb HTTP/1.1',
    'GET /a\\b HTTP/1.1',
    'GET http://a.invalid/x HTTP/1.1',
    'CONNECT /x HTTP/1.1',
    'get / HTTP/1.1',
    'GET  HTTP/1.1',
    'GET / HTTP/1.0',
], ids=['double-slash', 'dot-dot', 'encoded', 'backslash', 'absolute-form', 'connect',
        'lowercase-method', 'empty-target', 'http-1.0'])
def test_a_request_line_outside_the_origin_form_is_refused(line):
    with pytest.raises(wire.BadRequest):
        wire.read_request(io.BytesIO(_framed(line)))


def test_an_empty_stream_is_a_bad_request_not_an_empty_request():
    with pytest.raises(wire.BadRequest):
        wire.read_request(io.BytesIO(b''))


def test_the_bridge_admits_only_the_execution_broker_token_shape():
    def head(value):
        return wire.Request('POST', '/v1/messages', (('Authorization', value),))
    assert wire._admit_bridge(head('Bearer brk_' + TOKEN_CHARS)) == wire.MAX_BODY
    assert wire._admit_bridge(head('bearer brk_' + TOKEN_CHARS)) == wire.MAX_BODY
    for bad in ('Bearer brk_' + TOKEN_CHARS + ' ', 'Bearer  brk_' + TOKEN_CHARS, 'Basic x'):
        with pytest.raises(wire.Unauthorized):
            wire._admit_bridge(head(bad))


def test_frame_writes_the_length_it_will_check_and_drops_the_callers_length():
    req = wire.Request('POST', '/v1/messages', (('Content-Length', '999'),
                                                ('Content-Type', 'application/json')), b'{}')
    assert wire.frame(req) == (b'POST /v1/messages HTTP/1.1\r\nContent-Type: application/json\r\n'
                               b'Content-Length: 2\r\n\r\n{}')


# ── broker_bridge: the listener, with a fake server, a fake socket and a fake pipe ──


class FakeServer:
    def __init__(self, addr, handler, bind_and_activate=True):
        self.server_address = (addr[0], 4321)
        self.daemon_threads = False

    def serve_forever(self):
        pass

    def shutdown(self):
        pass

    def server_close(self):
        pass


class FakeSock:
    def __init__(self, raw):
        self.rfile = io.BytesIO(raw)
        self.sent = []
        self.timeouts = []

    def settimeout(self, t):
        self.timeouts.append(t)

    def makefile(self, mode):
        return self.rfile

    def sendall(self, data):
        self.sent.append(data)

    def recv(self, n):
        return b''

    def shutdown(self, how):
        pass


class FakePipe:
    def __init__(self, reply=b''):
        self.sent, self._reply, self.closed = b'', reply, False

    def sendall(self, data):
        self.sent += data

    def recv(self, n):
        out, self._reply = self._reply[:n], self._reply[n:]
        return out

    def close(self):
        self.closed = True


class FakeTimer:
    made = []

    def __init__(self, interval, fn, args):
        self.cancelled = False
        FakeTimer.made.append(self)

    def start(self):
        pass

    def cancel(self):
        self.cancelled = True


@pytest.fixture
def listener(monkeypatch):
    monkeypatch.setattr(wire.socketserver, 'ThreadingTCPServer', FakeServer)
    FakeTimer.made = []
    return monkeypatch


def _brk_request(extra=(), body=b''):
    lines = ['POST /v1/messages HTTP/1.1', 'Authorization: Bearer brk_' + TOKEN_CHARS,
             'Content-Type: application/json', 'Content-Length: %d' % len(body)] + list(extra)
    return _head(*lines) + body


def test_the_pipe_gets_the_token_and_forwardable_headers_and_never_a_cookie_or_key(listener):
    pipe = FakePipe(b'HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n')
    bridge = wire.Bridge(lambda: pipe, timer=FakeTimer)
    sock = FakeSock(_brk_request(['Cookie: session=1', 'X-Api-Key: ' + KEY,
                                  'Anthropic-Version: 2023-06-01']))
    bridge.serve(sock)
    assert b'Authorization: Bearer brk_' in pipe.sent
    assert b'Anthropic-Version: 2023-06-01' in pipe.sent
    assert b'Cookie' not in pipe.sent and b'X-Api-Key' not in pipe.sent
    assert b''.join(sock.sent) == b'HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n'
    assert pipe.closed


def test_a_refused_head_gets_a_local_refusal_and_the_pipe_is_never_opened(listener):
    opened = []
    bridge = wire.Bridge(lambda: opened.append(1) or FakePipe(), timer=FakeTimer)
    sock = FakeSock(_head('GET /x HTTP/1.1', 'Authorization: Basic abc'))
    bridge.serve(sock)
    assert opened == []
    assert sock.sent[0].startswith(b'HTTP/1.1 401 Refused')


def test_a_full_slot_set_is_503_and_counted_and_the_pipe_is_not_opened(listener):
    opened = []
    bridge = wire.Bridge(lambda: opened.append(1) or FakePipe(), concurrent=1, timer=FakeTimer)
    assert bridge._slots.acquire(blocking=False)
    sock = FakeSock(_brk_request())
    bridge.serve(sock)
    assert sock.sent[0].startswith(b'HTTP/1.1 503 Busy')
    assert bridge.busy_refused == 1 and opened == []


def test_an_unreachable_pipe_is_502_and_a_crashing_connect_is_500(listener):
    def unreachable():
        raise OSError('no pipe')

    def crashing():
        raise RuntimeError('bug')
    sock = FakeSock(_brk_request())
    wire.Bridge(unreachable, timer=FakeTimer).serve(sock)
    assert sock.sent[0].startswith(b'HTTP/1.1 502 Bad Gateway')
    sock = FakeSock(_brk_request())
    wire.Bridge(crashing, timer=FakeTimer).serve(sock)
    assert sock.sent[0].startswith(b'HTTP/1.1 500 Internal Error')


def test_the_connection_is_bounded_by_the_idle_timeout_and_its_deadline_timer_is_cancelled(listener):
    pipe = FakePipe(b'HTTP/1.1 204 No Content\r\n\r\n')
    bridge = wire.Bridge(lambda: pipe, idle_s=7.5, timer=FakeTimer)
    sock = FakeSock(_brk_request())
    bridge.serve(sock)
    assert sock.timeouts[0] == 7.5
    assert FakeTimer.made and all(t.cancelled for t in FakeTimer.made)


# ── broker: grants, the pipe-side request, destination, credentials and the key scrub ──


class FakeTransport:
    def __init__(self):
        self.closed = []

    def create(self, name, principal):
        return object()

    def launch_bridge(self, endpoint, binding):
        return 50001

    def cancel(self):
        pass

    def close(self, endpoint):
        self.closed.append(endpoint)


class FakeResp:
    def __init__(self, status=200, chunks=(), headers=(), reason='OK'):
        self.status, self.reason = status, reason
        self._chunks, self._headers = list(chunks), list(headers)

    def getheaders(self):
        return list(self._headers)

    def read1(self, n):
        return self._chunks.pop(0) if self._chunks else b''


def _binding(model='m1', **over):
    base = dict(core_instance='core_1', execution_id='exe_1', process_seq=1, principal='pr_1',
                route_decision_id='rd_1', account_id='acc_1', harness_id='claude', model=model,
                upstream=broker.Upstream('https://api.example.invalid'),
                limits=broker.BrokerLimits(max_requests=5))
    base.update(over)
    return broker.BrokerBinding(**base)


def _broker(send, *, transport=None, resolve=None, pool=broker.POOL, live=None, creds=None):
    return broker.Broker(
        core_instance='core_1', live=live or (lambda b, d: True),
        credentials=creds or (lambda b: {'x-api-key': KEY}),
        upstream_of=lambda acc: None,
        limits=broker.BrokerLimits(max_requests=5),
        transport=transport or FakeTransport(),
        resolve=resolve or (lambda host, port: ['93.184.216.34']),
        send=send, pool=pool, audit=None)


def _message(token, body=b'{"model": "m1"}', extra=()):
    lines = ['POST /v1/messages HTTP/1.1', 'Authorization: Bearer ' + token,
             'Content-Type: application/json', 'Content-Length: %d' % len(body)] + list(extra)
    return _head(*lines) + body


def _serve(b, raw, principal='pr_1', endpoint=None):
    out = []
    row = b.serve(io.BytesIO(raw), out.append, principal, endpoint)
    return b''.join(out), row


def _granted(b, binding=None):
    token, _, endpoint, _ = b.issue(binding or _binding())
    return token, endpoint


def _no_send(*a, **k):
    raise AssertionError('the upstream was called')


def test_a_request_for_a_path_that_is_not_brokered_is_404_and_no_upstream_call_is_made():
    b = _broker(_no_send)
    token, _ = _granted(b)
    out, row = _serve(b, _head('GET /v1/models HTTP/1.1', 'Authorization: Bearer ' + token))
    assert out.startswith(b'HTTP/1.1 404 Refused') and row['status'] == 404


def test_a_token_that_is_not_a_broker_token_or_is_unknown_is_401():
    b = _broker(_no_send)
    _granted(b)
    out, _ = _serve(b, _message('brk_' + 'x' * 20))
    assert out.startswith(b'HTTP/1.1 401')
    out, _ = _serve(b, _message('sk-' + 'x' * 20))
    assert out.startswith(b'HTTP/1.1 401')


def test_a_pipe_client_that_is_not_the_execution_it_was_issued_to_is_403():
    b = _broker(_no_send)
    token, _ = _granted(b)
    out, _ = _serve(b, _message(token), principal='pr_other')
    assert out.startswith(b'HTTP/1.1 403')


def test_a_grant_that_is_no_longer_live_is_401_and_is_revoked():
    b = _broker(_no_send, live=lambda binding, d: False)
    token, _ = _granted(b)
    out, _ = _serve(b, _message(token))
    assert out.startswith(b'HTTP/1.1 401')
    assert b.reach('exe_1') is None


def test_the_request_ceiling_is_enforced_and_a_second_grant_for_the_execution_replaces_the_first():
    sent = []

    def send(up, addrs, method, path, headers, body, timeout):
        sent.append(path)
        return FakeResp(200, [b'{}'])
    b = _broker(send)
    token, _ = _granted(b, _binding(limits=broker.BrokerLimits(max_requests=1)))
    _serve(b, _message(token))
    out, _ = _serve(b, _message(token))
    assert out.startswith(b'HTTP/1.1 429') and len(sent) == 1
    second, _ = _granted(b, _binding(limits=broker.BrokerLimits(max_requests=1)))
    out, _ = _serve(b, _message(token))
    assert out.startswith(b'HTTP/1.1 401')
    out, _ = _serve(b, _message(second))
    assert out.startswith(b'HTTP/1.1 200')


def test_a_foreign_credential_in_a_forwarded_header_is_403_before_any_upstream_call():
    b = _broker(_no_send)
    token, _ = _granted(b)
    out, _ = _serve(b, _message(token, extra=['Anthropic-Beta: ' + FOREIGN]))
    assert out.startswith(b'HTTP/1.1 403')


def test_a_credential_that_is_not_one_api_key_is_403_before_any_upstream_call():
    b = _broker(_no_send, creds=lambda binding: {'x-api-key': FOREIGN})
    token, _ = _granted(b)
    out, _ = _serve(b, _message(token))
    assert out.startswith(b'HTTP/1.1 403')


def test_a_stream_that_carries_the_key_split_across_chunks_is_cut_and_the_grant_revoked():
    def send(up, addrs, method, path, headers, body, timeout):
        return FakeResp(200, [b'data: ' + KEY[:9].encode(), KEY[9:].encode() + b' tail'],
                        [('Content-Type', 'text/event-stream')])
    b = _broker(send)
    token, _ = _granted(b)
    out, _ = _serve(b, _message(token))
    assert KEY.encode() not in out
    assert b.reach('exe_1') is None


def test_an_error_body_that_carries_the_key_is_dropped_whole():
    def send(up, addrs, method, path, headers, body, timeout):
        return FakeResp(500, [b'upstream said ' + KEY.encode()], [('Content-Type', 'text/plain')])
    b = _broker(send)
    token, _ = _granted(b)
    out, _ = _serve(b, _message(token))
    assert out.startswith(b'HTTP/1.1 500') and b'Content-Length: 0' in out
    assert KEY.encode() not in out


def test_a_response_header_that_carries_the_key_is_not_relayed():
    def send(up, addrs, method, path, headers, body, timeout):
        return FakeResp(200, [b'{}'], [('X-Echo', KEY), ('X-Ok', 'yes')])
    b = _broker(send)
    token, _ = _granted(b)
    out, _ = _serve(b, _message(token))
    assert KEY.encode() not in out and b'X-Ok: yes' in out


def test_a_redirect_is_never_followed_and_is_answered_502():
    calls = []

    def send(up, addrs, method, path, headers, body, timeout):
        calls.append(path)
        return FakeResp(302, [b''], [('Location', 'https://elsewhere.invalid/')], 'Found')
    b = _broker(send)
    token, _ = _granted(b)
    out, _ = _serve(b, _message(token))
    assert out.startswith(b'HTTP/1.1 502') and calls == ['/v1/messages']


def test_an_upstream_failure_is_502_and_the_request_is_never_retried():
    calls = []

    def send(*a, **k):
        calls.append(1)
        raise OSError('reset by peer')
    b = _broker(send)
    token, _ = _granted(b)
    out, _ = _serve(b, _message(token))
    assert out.startswith(b'HTTP/1.1 502') and calls == [1]


def test_a_destination_with_credentials_or_a_query_is_refused_before_anything_is_resolved():
    for url in ('https://user:pw@api.example.invalid', 'https://api.example.invalid/?q=1'):
        with pytest.raises(broker.Refused) as err:
            broker.check_destination(broker.Upstream(url), lambda h, p: ['93.184.216.34'])
        assert err.value.status == 403


@pytest.mark.parametrize('addr', ['127.0.0.1', '10.0.0.5', '::1', '::ffff:127.0.0.1', '100.64.0.1'],
                         ids=['loopback', 'private', 'v6-loopback', 'v4-mapped-loopback', 'cgnat'])
def test_a_name_that_resolves_to_a_non_public_address_is_403(addr):
    with pytest.raises(broker.Refused) as err:
        broker.check_destination(broker.Upstream('https://api.example.invalid'),
                                 lambda h, p: [addr])
    assert err.value.status == 403


def test_a_name_that_does_not_resolve_is_502_and_so_is_one_that_answers_too_slowly(monkeypatch):
    def nothing(h, p):
        raise OSError('no such host')
    with pytest.raises(broker.Refused) as err:
        broker.check_destination(broker.Upstream('https://api.example.invalid'), nothing)
    assert err.value.status == 502
    monkeypatch.setattr(broker, 'RESOLVE_TIMEOUT_S', 0.05)
    release = threading.Event()

    def slow(h, p):
        release.wait(5)
        return ['93.184.216.34']
    with pytest.raises(broker.Refused) as err:
        broker.check_destination(broker.Upstream('https://api.example.invalid'), slow)
    release.set()
    assert err.value.status == 502


def test_a_provider_proxy_is_only_an_exact_loopback_http_endpoint():
    proxy = broker.Upstream('http://127.0.0.1:8080', kind='provider_proxy')
    assert broker.check_destination(proxy) == ['127.0.0.1']
    for url in ('http://10.0.0.5:8080', 'http://localhost:8080', 'http://127.0.0.1'):
        with pytest.raises(broker.Refused):
            broker.check_destination(broker.Upstream(url, kind='provider_proxy'))


def test_a_broker_without_a_request_ceiling_or_for_another_core_issues_nothing():
    b = _broker(_no_send)
    with pytest.raises(broker.Refused):
        b.issue(_binding(limits=broker.BrokerLimits(max_requests=None)))
    with pytest.raises(broker.Refused):
        b.issue(_binding(core_instance='core_2'))
    assert b.reach('exe_1') is None


def test_closing_the_broker_refuses_new_grants_and_revokes_the_live_ones():
    transport = FakeTransport()
    b = _broker(_no_send, transport=transport)
    _granted(b)
    assert b.close() == 1
    assert len(transport.closed) == 1
    with pytest.raises(broker.BrokerUnavailable):
        b.issue(_binding())


def test_the_audit_keeps_only_the_last_rows_however_many_requests_come():
    b = _broker(_no_send)
    for _ in range(broker.AUDIT_MAX + 50):
        _serve(b, _head('GET /nope HTTP/1.1'))
    assert len(b.audit) == broker.AUDIT_MAX


def test_a_body_that_is_not_one_json_object_naming_the_pinned_model_is_refused():
    b = _broker(_no_send)
    token, _ = _granted(b)
    dup, _ = _serve(b, _message(token, body=b'{"model": "m1", "model": "m2"}'))
    assert dup.startswith(b'HTTP/1.1 400')
    other, _ = _serve(b, _message(token, body=b'{"model": "m9"}'))
    assert other.startswith(b'HTTP/1.1 403')
    bad, _ = _serve(b, _message(token, body=b'\xff{}'))
    assert bad.startswith(b'HTTP/1.1 400')
    deep, _ = _serve(b, _message(token, body=b'[' * 100000))
    assert deep.startswith(b'HTTP/1.1 400')


def test_the_broker_share_of_the_pool_answers_a_second_concurrent_request_with_503():
    release, entered = threading.Event(), threading.Event()

    def send(up, addrs, method, path, headers, body, timeout):
        entered.set()
        release.wait(5)
        return FakeResp(200, [b'{}'])
    b = _broker(send, pool=4)
    token, _ = _granted(b)
    first = []
    t = threading.Thread(target=lambda: first.append(_serve(b, _message(token))))
    t.start()
    try:
        assert entered.wait(5)
        out, _ = _serve(b, _message(token))
        assert out.startswith(b'HTTP/1.1 503')
    finally:
        release.set()
        t.join(5)
    assert first and first[0][0].startswith(b'HTTP/1.1 200')


# ── staging: containment, verification, the build, the seed wrappers ──


@pytest.fixture
def home(tmp_path, monkeypatch):
    base = tmp_path / 'home'
    runtime = base / 'runtime'
    runtime.mkdir(parents=True)
    monkeypatch.setattr(paths, 'archeus_home', lambda *a, **k: str(base))
    monkeypatch.setattr(paths, 'runtime_dir', lambda *a, **k: str(runtime))
    return base, runtime


@pytest.fixture
def runtime_source(tmp_path):
    src = tmp_path / 'install'
    (src / 'Lib').mkdir(parents=True)
    (src / 'python.exe').write_bytes(b'exe')
    (src / ('python%d%d.dll' % sys.version_info[:2])).write_bytes(b'dll')
    (src / 'Lib' / 'os.py').write_bytes(b'# os\n')
    hook = tmp_path / 'hook.py'
    hook.write_bytes(b'print(1)\n')
    return str(src), str(hook)


def _sha(data):
    import hashlib
    return hashlib.sha256(data).hexdigest()


def test_a_path_outside_the_runtime_folder_is_not_inside_it_and_a_sibling_prefix_is_not_either(
        tmp_path):
    root = os.path.realpath(str(tmp_path / 'runtime'))
    os.makedirs(root)
    os.makedirs(root + '-evil')
    with pytest.raises(staging.StageError):
        staging._inside(root, os.path.join(root + '-evil', 'x'))
    with pytest.raises(staging.StageError):
        staging._inside(root, str(tmp_path / 'elsewhere'))
    staging._inside(root, os.path.join(root, 'Lib', 'os.py'))


def test_verify_refuses_a_stage_that_is_not_directly_under_the_runtime_folder(home):
    base, runtime = home
    other = base / 'other' / 'x'
    other.mkdir(parents=True)
    with pytest.raises(staging.StageError):
        staging.verify(str(other))
    with pytest.raises(staging.StageError):
        staging.verify(str(runtime / 'x' / '..' / '..' / 'other'))


def _manifest_dir(top, files):
    import json
    top.mkdir(parents=True)
    for name, data in files.items():
        (top / name).write_bytes(data)
    raw = json.dumps({'files': [[n, len(d), _sha(d)] for n, d in files.items()]}).encode()
    (top / staging.MANIFEST).write_bytes(raw)
    return _sha(raw)


def test_a_tree_that_matches_its_manifest_is_accepted_and_named_by_the_manifest_digest(tmp_path):
    top = tmp_path / 'stage'
    digest = _manifest_dir(top, {'a.txt': b'abc'})
    assert staging._tree(str(top)) == digest


def test_a_tree_whose_file_was_changed_after_its_manifest_is_refused(tmp_path):
    top = tmp_path / 'stage'
    _manifest_dir(top, {'a.txt': b'abc'})
    (top / 'a.txt').write_bytes(b'abd')
    with pytest.raises(staging.StageError):
        staging._tree(str(top))


def test_a_tree_with_a_file_its_manifest_does_not_name_is_refused(tmp_path):
    top = tmp_path / 'stage'
    _manifest_dir(top, {'a.txt': b'abc'})
    (top / 'extra.py').write_bytes(b'x')
    with pytest.raises(staging.StageError):
        staging._tree(str(top))


def test_a_tree_missing_a_file_its_manifest_names_is_refused(tmp_path):
    top = tmp_path / 'stage'
    _manifest_dir(top, {'a.txt': b'abc', 'b.txt': b'def'})
    (top / 'b.txt').unlink()
    with pytest.raises(staging.StageError):
        staging._tree(str(top))


def test_a_file_with_a_second_name_is_refused_as_an_alias(tmp_path, monkeypatch):
    top = tmp_path / 'stage'
    _manifest_dir(top, {'a.txt': b'abc'})
    real = staging._entry

    def second_name(path, is_dir=None):
        st = real(path, is_dir)
        if path.endswith('a.txt'):
            return SimpleNamespace(st_mode=st.st_mode, st_size=st.st_size, st_nlink=2)
        return st
    monkeypatch.setattr(staging, '_entry', second_name)
    with pytest.raises(staging.StageError):
        staging._tree(str(top))


@pytest.mark.xfail(strict=True, reason="defect: archeus/node/staging.py:175-203 _tree walks only "
                   "files, so an empty folder added to a verified stage is not extra (the docstring "
                   "says nothing extra)")
def test_an_empty_folder_added_to_a_stage_is_extra_and_is_refused(home, runtime_source):
    source, hook = runtime_source
    final = staging.stage(source, hook)
    os.mkdir(os.path.join(final, 'Lib', 'injected'))
    with pytest.raises(staging.StageError):
        staging.verify(final)


def test_a_stage_is_built_once_and_a_second_call_returns_the_same_verified_folder(
        home, runtime_source):
    source, hook = runtime_source
    first = staging.stage(source, hook)
    assert os.path.basename(first) == os.path.basename(staging.stage(source, hook))
    assert staging.verify(first) == first


def test_a_runtime_file_that_changes_after_it_was_planned_stops_the_stage(
        home, runtime_source, monkeypatch):
    source, hook = runtime_source
    monkeypatch.setattr(staging, '_source', lambda root, rel, src: SimpleNamespace(
        st_ino=0, st_dev=0, st_size=-1, st_mtime_ns=0))
    _, runtime = home
    with pytest.raises(staging.StageError):
        staging.stage(source, hook)
    assert not [n for n in os.listdir(runtime) if len(n) == 64]
    assert any(n.startswith('.tmp-') for n in os.listdir(runtime))


def test_a_runtime_without_its_interpreter_is_refused_before_anything_is_written(
        home, runtime_source):
    source, hook = runtime_source
    os.remove(os.path.join(source, 'python.exe'))
    _, runtime = home
    with pytest.raises(staging.StageError):
        staging.stage(source, hook)
    assert os.listdir(runtime) == []


def test_two_stagers_racing_to_publish_the_same_stage_both_get_the_verified_folder(
        home, runtime_source, monkeypatch):
    source, hook = runtime_source
    final = staging.stage(source, hook)
    real_present = staging._present
    seen = []

    def absent_once(p):
        if p == final and not seen:
            seen.append(p)
            return False
        return real_present(p)
    monkeypatch.setattr(staging, '_present', absent_once)

    def lost_race(src, dst):
        raise OSError('the destination exists')
    monkeypatch.setattr(staging.os, 'rename', lost_race)
    assert staging.stage(source, hook) == final


def test_a_failed_publish_leaves_its_temporary_folder_for_removal_by_a_later_card(
        home, runtime_source, monkeypatch):
    source, hook = runtime_source
    _, runtime = home
    monkeypatch.setattr(staging, '_tree', lambda top: 'f' * 64)
    with pytest.raises(staging.StageError):
        staging.stage(source, hook)
    assert any(n.startswith('.tmp-') for n in os.listdir(runtime))


def test_an_os_error_from_the_seeding_is_a_stage_error_that_names_no_path(monkeypatch):
    def leaks(*args):
        raise OSError('C:\\Users\\example\\secret\\file')
    monkeypatch.setattr(staging.seed, 'seed_copy', leaks)
    with pytest.raises(staging.StageError) as err:
        staging.seed_execution({}, 'dest')
    assert 'secret' not in str(err.value)
    assert isinstance(err.value.__cause__, OSError)


def test_a_pinned_copy_whose_pins_name_a_path_outside_the_folder_is_refused_and_nothing_is_made(
        tmp_path):
    src = tmp_path / 'sdk'
    src.mkdir()
    dest = tmp_path / 'copied'
    with pytest.raises(staging.StageError):
        staging.stage_mxc(str(src), str(dest), pins={'../evil.dll': 'a' * 64})
    assert not dest.exists()
    assert not (tmp_path / 'evil.dll').exists()
