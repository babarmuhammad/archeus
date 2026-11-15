"""T-1964: handler probes for archeus/node/broker.py (issue, authorize, serve, check_destination),
the edges no existing broker test pins (checked by grep over tests/v1/unit/*broker* and the
test_gaps*node_broker* files; the ceilings 0, -1, None, 2.0, '3', the body, concurrency and
deadline refusals 0, -0.5, '60', True, None, the empty and non-str identity fields, and the
header-ceiling and split-key cases are already pinned there and are not repeated). Each
probe names its source line.

Strict xfails (source defects):
X1 broker.py:308 and :310  a bool request ceiling is accepted: the check is
                           isinstance(..., int), which admits bool, so max_requests=True
                           issues a one-request grant. :313 already refuses bool with
                           type(v) is int, so the intent is to refuse it.
X2 broker.py:314           an infinite or bool deadline is accepted at issue. An infinite
                           deadline never trips the stream and error-body checks at
                           broker.py:579 and :599 (`> b.limits.deadline_s`), so the grant's
                           response has no time bound.

Fakes only: an in-memory transport, a scripted upstream send, a resolver lambda and
io.BytesIO for the pipe. No socket, pipe, process or network is opened, and no path or
environment variable is read.
"""

import io
import math
from types import SimpleNamespace

import pytest

from archeus.node import broker as B

CORE = 'core1'
EXEC = 'exec-a'
PRINCIPAL = 'archeus.x'
MODEL = 'claude-x'
UP = 'https://api.example.com'
PUBLIC = '93.184.216.34'
KEY = 'sk-ant-api03-UPSTREAM-SECRET'
BODY = b'{"model":"claude-x","messages":[]}'
POST = 'POST /v1/messages HTTP/1.1'


class Transport:
    def __init__(self):
        self.created, self.closed = [], []

    def create(self, name, principal):
        self.created.append(name)
        return 'ep%d' % len(self.created)

    def launch_bridge(self, endpoint, binding):
        return 4321

    def cancel(self):
        pass

    def close(self, endpoint):
        self.closed.append(endpoint)


class Resp:
    def __init__(self, status=200, headers=(), chunks=(b'ok',), reason='OK'):
        self.status, self.reason = status, reason
        self._h, self._c = list(headers), list(chunks)

    def getheaders(self):
        return self._h

    def read1(self, n):
        return self._c.pop(0) if self._c else b''


def build(**over):
    w = SimpleNamespace(t=Transport(), state=SimpleNamespace(live=True, upstream=[],
                                                              reply=None, error=None,
                                                              sent=[]))

    def send(up, addrs, method, path, headers, body, timeout):
        w.state.sent.append(dict(headers))
        w.state.upstream.append((method, path))
        if w.state.error is not None:
            raise w.state.error
        return w.state.reply or Resp()

    kw = dict(core_instance=CORE, live=lambda bd, d: w.state.live,
              credentials=lambda bd: {'x-api-key': KEY}, upstream_of=lambda a: B.Upstream(UP),
              limits=B.BrokerLimits(max_requests=50), transport=w.t,
              resolve=lambda h, p: [PUBLIC], send=send)
    kw.update(over)
    w.b = B.Broker(**kw)
    return w


@pytest.fixture
def world():
    return build()


def binding(**kw):
    base = dict(core_instance=CORE, execution_id=EXEC, process_seq=1, principal=PRINCIPAL,
                route_decision_id='rte_1', account_id='acc_1', harness_id='claude_code',
                model=MODEL, upstream=B.Upstream(UP), limits=B.BrokerLimits(max_requests=3))
    base.update(kw)
    return B.BrokerBinding(**base)


def grant(w, **kw):
    token, d, endpoint, _ = w.b.issue(binding(**kw))
    return token, d, endpoint


def wire(line, auth=None, body=BODY, extra=()):
    head = [line, 'Host: 127.0.0.1:4321', *extra]
    if auth is not None:
        head.append('Authorization: ' + auth)
    if body is not None:
        head.append('Content-Length: %d' % len(body))
    return ('\r\n'.join(head) + '\r\n\r\n').encode('latin-1') + (body or b'')


def send_raw(w, data, endpoint, principal=PRINCIPAL):
    out = []
    row = w.b.serve(io.BytesIO(data), out.append, principal, endpoint)
    return row, b''.join(out)


def test_a_valid_request_is_relayed_once_and_only_the_upstream_key_goes_up(world):
    token, _, endpoint = grant(world)
    row, out = send_raw(world, wire(POST, 'Bearer ' + token), endpoint)
    assert row['status'] == 200 and out.startswith(b'HTTP/1.1 200 ')
    assert world.state.upstream == [('POST', '/v1/messages')]
    sent = world.state.sent[0]
    assert sent['x-api-key'] == KEY and 'authorization' not in sent


@pytest.mark.parametrize('field', ['principal', 'execution_id', 'account_id', 'harness_id', 'model'])
def test_an_unhashable_identity_value_is_403_at_issue_and_creates_nothing(world, field):
    with pytest.raises(B.Refused) as refused:
        world.b.issue(binding(**{field: ['x']}))
    assert refused.value.status == 403
    assert world.t.created == []


def test_a_nan_deadline_is_refused_at_issue(world):
    with pytest.raises(B.Refused) as refused:
        world.b.issue(binding(limits=B.BrokerLimits(max_requests=3, deadline_s=math.nan)))
    assert refused.value.status == 403
    assert world.t.created == []


@pytest.mark.xfail(strict=True, reason=(
    'broker.py:308 and broker.py:310: max_requests=True passes isinstance(..., int), so a bool '
    'ceiling (one request) is issued; broker.py:313 already refuses bool with type(v) is int'))
@pytest.mark.parametrize('where', ['core', 'binding'])
def test_a_bool_request_ceiling_is_refused_at_issue(where):
    if where == 'core':
        w = build(limits=B.BrokerLimits(max_requests=True))
        bd = binding()
    else:
        w = build()
        bd = binding(limits=B.BrokerLimits(max_requests=True))
    with pytest.raises(B.Refused) as refused:
        w.b.issue(bd)
    assert refused.value.status == 403
    assert w.t.created == []


@pytest.mark.xfail(strict=True, reason=(
    'broker.py:314: isinstance(deadline_s, (int, float)) and > 0 admits an infinite and a bool '
    'deadline; an infinite deadline never trips the checks at broker.py:579 and :599, so the '
    'grant response has no time bound'))
@pytest.mark.parametrize('deadline', [math.inf, True])
def test_an_infinite_or_bool_deadline_is_refused_at_issue(world, deadline):
    with pytest.raises(B.Refused) as refused:
        world.b.issue(binding(limits=B.BrokerLimits(max_requests=3, deadline_s=deadline)))
    assert refused.value.status == 403
    assert world.t.created == []


@pytest.mark.parametrize('token', [None, b'brk_x', ['brk_x'], {'t': 'brk_x'}, 'brk_',
                                   'brk-x', 'x' * 5000])
def test_a_token_that_is_not_a_broker_string_is_401_and_is_never_hashed_or_compared(world, token):
    grant(world)
    with pytest.raises(B.Refused) as refused:
        world.b.authorize(token, PRINCIPAL)
    assert refused.value.status == 401


def test_an_unhashable_pipe_principal_is_403_and_the_grant_survives(world):
    token, _, endpoint = grant(world)
    with pytest.raises(B.Refused) as refused:
        world.b.authorize(token, ['archeus.x'], endpoint)
    assert refused.value.status == 403
    g, _ = world.b.authorize(token, PRINCIPAL, endpoint)
    assert g['binding'].execution_id == EXEC


def test_a_token_held_by_another_principal_is_403_and_the_grant_is_not_revoked(world):
    token, _, endpoint = grant(world)
    with pytest.raises(B.Refused) as refused:
        world.b.authorize(token, 'archeus.other', endpoint)
    assert refused.value.status == 403
    assert world.b.reach(EXEC) is not None


def test_a_token_presented_at_another_endpoint_is_403(world):
    token, _, _ = grant(world)
    with pytest.raises(B.Refused) as refused:
        world.b.authorize(token, PRINCIPAL, 'ep-elsewhere')
    assert refused.value.status == 403


def test_a_revoked_grant_is_401_at_serve_and_never_reaches_upstream(world):
    token, _, endpoint = grant(world)
    world.b.revoke(EXEC)
    row, out = send_raw(world, wire(POST, 'Bearer ' + token), endpoint)
    assert row['status'] == 401 and out.startswith(b'HTTP/1.1 401 ')
    assert world.state.upstream == []


def test_a_grant_the_core_no_longer_holds_live_is_revoked_and_stays_refused(world):
    token, _, endpoint = grant(world)
    world.state.live = False
    row, _ = send_raw(world, wire(POST, 'Bearer ' + token), endpoint)
    assert row['status'] == 401
    assert world.b.reach(EXEC) is None and world.t.closed == [endpoint]
    world.state.live = True
    row, _ = send_raw(world, wire(POST, 'Bearer ' + token), endpoint)
    assert row['status'] == 401
    assert world.state.upstream == []


@pytest.mark.parametrize('line, status', [
    ('POST /V1/MESSAGES HTTP/1.1', 404),
    ('POST /v1/messages/ HTTP/1.1', 404),
    ('POST /v1/messages?beta=TRUE HTTP/1.1', 404),
    ('POST /v1/messages?beta=true&x=1 HTTP/1.1', 404),
    ('GET /v1/messages HTTP/1.1', 404),
    ('post /v1/messages HTTP/1.1', 400),
    ('POST /v1/messages\x01 HTTP/1.1', 400),
])
def test_a_route_variant_that_is_not_the_brokered_endpoint_is_refused_and_not_counted(
        world, line, status):
    token, d, endpoint = grant(world)
    row, out = send_raw(world, wire(line, 'Bearer ' + token), endpoint)
    assert row['status'] == status and out.startswith(b'HTTP/1.1 %d ' % status)
    assert world.state.upstream == []
    assert world.b._grants[d]['requests'] == 0


@pytest.mark.parametrize('line, status', [
    ('HEAD /api/hello HTTP/1.1', 204),
    ('GET /api/hello HTTP/1.1', 404),
    ('HEAD /api/hello?x=1 HTTP/1.1', 404),
    ('HEAD /API/hello HTTP/1.1', 404),
])
def test_the_hello_probe_answers_only_the_exact_head_and_never_counts_a_request(world, line, status):
    token, d, endpoint = grant(world)
    row, out = send_raw(world, wire(line, 'Bearer ' + token, body=None), endpoint)
    assert row['status'] == status and out.startswith(b'HTTP/1.1 %d ' % status)
    assert world.state.upstream == []
    assert world.b._grants[d]['requests'] == 0


@pytest.mark.parametrize('auth_fmt, status', [
    ('BEARER %s', 200),
    ('bearer %s', 200),
    ('Bearer  %s', 200),
    ('Basic %s', 401),
    ('%s', 401),
])
def test_the_bearer_scheme_is_case_insensitive_and_any_other_scheme_is_401(world, auth_fmt, status):
    token, _, endpoint = grant(world)
    row, _ = send_raw(world, wire(POST, auth_fmt % token), endpoint)
    assert row['status'] == status


@pytest.mark.parametrize('names, status', [
    (['AUTHORIZATION'], 200),
    (['authorization'], 200),
    (['Authorization', 'authorization'], 400),
])
def test_header_names_are_matched_in_any_case_and_a_repeated_authorization_is_400(
        world, names, status):
    token, d, endpoint = grant(world)
    head = ['POST /v1/messages HTTP/1.1', 'Host: 127.0.0.1:4321']
    head += ['%s: Bearer %s' % (n, token) for n in names]
    head.append('Content-Length: %d' % len(BODY))
    data = ('\r\n'.join(head) + '\r\n\r\n').encode('latin-1') + BODY
    row, _ = send_raw(world, data, endpoint)
    assert row['status'] == status
    if status == 400:
        assert world.state.upstream == [] and world.b._grants[d]['requests'] == 0


@pytest.mark.parametrize('value, status', [
    ('-1', 400),
    ('+5', 400),
    ('1e3', 400),
    ('0x10', 400),
    ('99999999999999', 400),
    ('99999999999', 413),
])
def test_a_content_length_that_is_negative_non_numeric_or_huge_is_refused_before_any_body(
        world, value, status):
    token, _, endpoint = grant(world)
    head = [POST, 'Host: 127.0.0.1:4321', 'Authorization: Bearer ' + token,
            'Content-Length: ' + value]
    row, _ = send_raw(world, ('\r\n'.join(head) + '\r\n\r\n').encode('latin-1'), endpoint)
    assert row['status'] == status
    assert world.state.upstream == []


MODEL_BODIES = [
    (b'{"model":"claude-x"}', 200),
    (b'{"model":"claude-x","model":"claude-x"}', 400),
    (b'{"model":"claude-x","meta":{"model":"a","model":"b"}}', 400),
    (b'{"mod\\u0065l":"claude-x","model":"claude-x"}', 400),
    (b'{"model":["claude-x"]}', 403),
    (b'{"model":true}', 403),
    (b'{"model":"claude-x\\u0000"}', 403),
    (b'["claude-x"]', 403),
    (b'{"model":NaN}', 403),
    (b'{"model":"\xff"}', 400),
    pytest.param(b'[' * 100000, 400, id='deep-nesting'),
]


@pytest.mark.parametrize('body, status', MODEL_BODIES)
def test_the_body_must_name_the_pinned_model_exactly_once_and_never_reaches_upstream_otherwise(
        world, body, status):
    token, _, endpoint = grant(world)
    row, _ = send_raw(world, wire(POST, 'Bearer ' + token, body=body), endpoint)
    assert row['status'] == status
    assert world.state.upstream == ([('POST', '/v1/messages')] if status == 200 else [])


def test_an_exception_in_the_handler_answers_a_bare_500_and_leaks_no_text():
    def boom(bd):
        raise RuntimeError('leak brk_SECRETTOKEN %s' % KEY)

    w = build(credentials=boom)
    token, _, endpoint = grant(w)
    row, out = send_raw(w, wire(POST, 'Bearer ' + token), endpoint)
    assert row['status'] == 500
    assert out == b'HTTP/1.1 500 Internal Error\r\nContent-Length: 0\r\nConnection: close\r\n\r\n'
    assert b'SECRET' not in out and b'Traceback' not in out
    assert 'SECRET' not in repr(row) and 'brk_' not in repr(row)


def test_an_upstream_transport_error_answers_502_and_never_echoes_its_text(world):
    world.state.error = OSError('connect to %s failed' % KEY)
    token, _, endpoint = grant(world)
    row, out = send_raw(world, wire(POST, 'Bearer ' + token), endpoint)
    assert row['status'] == 502
    assert out == b'HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\nConnection: close\r\n\r\n'
    assert KEY.encode() not in out


def test_a_control_character_in_an_upstream_reason_or_header_is_not_relayed(world):
    world.state.reply = Resp(headers=[('X-A', 'v\x07'), ('X-Ok', 'fine')], reason='OK\x01')
    token, _, endpoint = grant(world)
    row, out = send_raw(world, wire(POST, 'Bearer ' + token), endpoint)
    assert row['status'] == 200
    assert out.startswith(b'HTTP/1.1 200 \r\n')
    assert b'\x01' not in out and b'\x07' not in out
    assert b'X-Ok: fine' in out and b'X-A' not in out


def test_the_audit_row_is_bounded_and_holds_no_token_or_key(world):
    token, _, endpoint = grant(world)
    long_row, _ = send_raw(world, wire('POST /' + 'a' * 400 + ' HTTP/1.1', 'Bearer ' + token),
                           endpoint)
    assert long_row['status'] == 404 and len(long_row['endpoint']) == 200
    ok_row, _ = send_raw(world, wire(POST, 'Bearer ' + token), endpoint)
    text = repr(ok_row) + repr(long_row)
    assert token not in text and KEY not in text and 'brk_' not in text


def test_a_loopback_ipv6_provider_proxy_is_the_only_non_public_destination_admitted():
    assert B.check_destination(B.Upstream('http://[::1]:8080', 'provider_proxy'),
                               lambda h, p: []) == ['::1']


@pytest.mark.parametrize('kind, url, answers', [
    ('provider_proxy', 'http://127.0.0.1', ['127.0.0.1']),
    ('provider_proxy', 'https://127.0.0.1:8443', ['127.0.0.1']),
    ('provider_proxy', 'http://api.example.com:8080', ['127.0.0.1']),
    ('https', 'https://u:p@api.example.com', [PUBLIC]),
    ('https', 'http://api.example.com', [PUBLIC]),
    ('https', 'https://api.example.com', ['100.64.0.1']),
    ('https', 'https://api.example.com', ['10.0.0.5']),
    ('https', 'https://api.example.com', [PUBLIC, '10.0.0.5']),
    ('https', 'https://api.example.com', []),
])
def test_an_upstream_that_is_not_a_plain_public_destination_is_403(kind, url, answers):
    with pytest.raises(B.Refused) as refused:
        B.check_destination(B.Upstream(url, kind), lambda h, p: answers)
    assert refused.value.status == 403
