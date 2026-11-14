"""Round-29 gap probes for archeus/node/broker.py (card T-1760, self-carded). Probes, file:line
in archeus/node/broker.py unless stated:

P1 strict xfail  grant max_header_bytes is ignored: serve() reads the head with the wire
                 defaults (serve read_request call, broker.py:496-497; field at :122).
P2 strict xfail  grant max_headers is ignored, same call (broker.py:496-497; field at :121).
P3 strict xfail  a key split across two upstream response headers is relayed whole: each
                 header is scrubbed alone (broker.py:560-562); the request side joins
                 forwarded values (broker.py:540).
P4               upstream framing and hop headers (Content-Length, Transfer-Encoding,
                 Upgrade, Trailer, Keep-Alive) never reach the child, on 2xx and on error
                 (broker.py:78-79, 560-562, 579-580).
P5               a resolver raising a non-OSError is a refusal at issue, nothing created
                 (look() catches OSError only: broker.py:191-195; issue path :340).
P6               a non-string principal observed on the pipe is a 403, not an error
                 (broker.py:438-439).
P7               a bearer value that is not ASCII or is long is a 401 (broker.py:430-437,
                 _bearer broker.py:651-653).

Controls (not probes): the same head is served under the default limits (P1, P2).

Pinned elsewhere, not repeated: redirects, the key in error bodies and stream chunks,
the response cap, resolver OSError and empty answers (test_broker_gaps.py), send_upstream
and the pinned TLS connection (test_broker_gaps.py), re-resolution per request
(test_gaps2_node_broker_b.py), `?beta=true&x=1` as 404 (test_broker_reader_red_team.py).

Fakes: an in-memory transport, a scripted upstream `send`, a resolver lambda. No socket,
no network, no home directory, no credential file.
"""

import io

import pytest

from archeus.core.domain import ids
from archeus.node import broker as B

MODEL = 'claude-x'
UPSTREAM_KEY = 'sk-ant-api03-UPSTREAM-SECRET'
BODY = b'{"model":"claude-x","messages":[{"role":"user","content":"hi"}]}'
SPLIT = (UPSTREAM_KEY[:17], UPSTREAM_KEY[17:])          # 'sk-ant-api03-UPST', 'REAM-SECRET'


class Transport:
    def __init__(self):
        self.created, self.closed = [], []

    def create(self, name, principal):
        self.created.append((name, principal))
        return 'ep%d' % len(self.created)

    def cancel(self):
        pass

    def launch_bridge(self, endpoint, binding):
        return 4321

    def close(self, endpoint):
        self.closed.append(endpoint)


class Resp:
    def __init__(self, status=200, headers=(), chunks=(b'ok',), reason='OK'):
        self.status, self.reason, self._h, self._c = status, reason, list(headers), list(chunks)

    def getheaders(self):
        return self._h

    def read1(self, n):
        return self._c.pop(0) if self._c else b''

    def read(self, n):
        data = b''.join(self._c)
        self._c = []
        return data[:n]


def make_broker(send=None, resolve=None, **kw):
    calls = []

    def default_send(up, addrs, method, path, headers, body, timeout):
        calls.append((method, path, dict(headers), body))
        return Resp()

    kw.setdefault('limits', B.BrokerLimits(max_requests=5))
    b = B.Broker(core_instance='core1', live=lambda bd, d: True,
                 credentials=lambda bd: {'x-api-key': UPSTREAM_KEY},
                 upstream_of=lambda a: B.Upstream('https://api.example.com'),
                 transport=Transport(), resolve=resolve or (lambda h, p: ['93.184.216.34']),
                 send=send or default_send, **kw)
    return b, calls


def binding(**kw):
    base = dict(core_instance='core1', execution_id=ids.new_id('execution'), process_seq=1,
                principal='archeus.x', route_decision_id='rte_1', account_id='acc_1',
                harness_id='claude_code', model=MODEL,
                upstream=B.Upstream('https://api.example.com'),
                limits=B.BrokerLimits(max_requests=3))
    base.update(kw)
    return B.BrokerBinding(**base)


def issue(b, **kw):
    token, d, _, _ = b.issue(binding(**kw))
    return token, d


def request(token, extra=(), body=BODY, target='/v1/messages'):
    lines = ['POST %s HTTP/1.1' % target, 'Host: 127.0.0.1:4321',
             'Authorization: Bearer %s' % token, 'Content-Length: %d' % len(body), *extra]
    return io.BytesIO(('\r\n'.join(lines) + '\r\n\r\n').encode('latin-1') + body)


def serve(b, data, principal='archeus.x'):
    out = []
    row = b.serve(data, out.append, principal)
    return b''.join(out), row


# P1: the grant's own header-bytes ceiling must bound the head.
@pytest.mark.xfail(strict=True, reason=(
    'defect: broker.py:496-497 calls wire.read_request without b.limits.max_header_bytes, '
    'so a grant ceiling of 256 bytes is ignored and a 1 KB header is served'))
def test_p1_the_grants_header_bytes_ceiling_bounds_the_head():
    b, calls = make_broker()
    token, _ = issue(b, limits=B.BrokerLimits(max_requests=3, max_header_bytes=256))
    out, row = serve(b, request(token, extra=['anthropic-beta: ' + 'x' * 1000]))
    assert row['status'] == 400 and calls == []


def test_p1_control_the_same_head_is_served_under_the_default_ceiling():
    b, calls = make_broker()
    token, _ = issue(b)
    out, row = serve(b, request(token, extra=['anthropic-beta: ' + 'x' * 1000]))
    assert row['status'] == 200 and len(calls) == 1


# P2: the grant's own header-count ceiling must bound the head.
@pytest.mark.xfail(strict=True, reason=(
    'defect: broker.py:496-497 calls wire.read_request without b.limits.max_headers, so a '
    'grant ceiling of 2 headers is ignored and a 6-header request is served'))
def test_p2_the_grants_header_count_ceiling_bounds_the_head():
    b, calls = make_broker()
    token, _ = issue(b, limits=B.BrokerLimits(max_requests=3, max_headers=2))
    out, row = serve(b, request(token, extra=['Accept: a', 'User-Agent: u', 'X-One: 1']))
    assert row['status'] == 400 and calls == []


def test_p2_control_the_same_request_is_served_under_the_default_count():
    b, calls = make_broker()
    token, _ = issue(b)
    out, row = serve(b, request(token, extra=['Accept: a', 'User-Agent: u', 'X-One: 1']))
    assert row['status'] == 200 and len(calls) == 1


# P3: a key split across two response headers must not reach the child whole.
@pytest.mark.xfail(strict=True, reason=(
    'defect: broker.py:560-562 scrubs each upstream response header alone, so the key split '
    'between two headers passes both; the request side joins its values (broker.py:540)'))
def test_p3_a_key_split_across_two_response_headers_is_not_relayed_whole():
    send = lambda up, addrs, m, p, h, body, t: Resp(
        headers=[('x-echo-a', SPLIT[0]), ('x-echo-b', SPLIT[1])])
    b, _ = make_broker(send=send)
    token, _ = issue(b)
    out, row = serve(b, request(token))
    assert not (SPLIT[0].encode() in out and SPLIT[1].encode() in out)


# P4: framing and hop headers from the upstream never reach the child.
HOP = [('Content-Length', '999'), ('Transfer-Encoding', 'chunked'), ('Upgrade', 'h2c'),
       ('Trailer', 'X-Sum'), ('Keep-Alive', 'timeout=5')]


@pytest.mark.parametrize('status', [200, 503])
def test_p4_upstream_framing_and_hop_headers_are_never_relayed(status):
    send = lambda *a: Resp(status=status, headers=HOP + [('request-id', 'r1')])
    b, _ = make_broker(send=send)
    token, _ = issue(b)
    out, row = serve(b, request(token))
    head = out.split(b'\r\n\r\n')[0].lower()
    assert b'content-length: 999' not in head
    for name in (b'transfer-encoding', b'upgrade:', b'trailer', b'keep-alive'):
        assert name not in head, name
    assert b'request-id: r1' in head and row['status'] == status


# P5: a resolver that raises something other than OSError refuses the grant at issue.
def _label_too_long(host, port):
    raise ValueError('label too long')


def test_p5_a_resolver_that_raises_a_non_os_error_issues_nothing():
    b, calls = make_broker(resolve=_label_too_long)
    with pytest.raises(B.Refused) as raised:
        b.issue(binding())
    assert raised.value.status == 502
    assert calls == [] and b.transport.created == [] and b._grants == {}


# P6: the principal the pipe observed is compared, never hashed or concatenated.
@pytest.mark.parametrize('principal', [None, 7, ['archeus.x']])
def test_p6_a_non_string_observed_principal_is_refused_not_raised(principal):
    b, calls = make_broker()
    token, _ = issue(b)
    out, row = serve(b, request(token), principal=principal)
    assert row['status'] == 403 and calls == [] and out.startswith(b'HTTP/1.1 403')


# P7: a bearer value that is not plain ASCII, or is long, is an unknown token: 401.
@pytest.mark.parametrize('token', ['brk_\xe9', 'brk_\xff\xfe', 'brk_' + 'A' * 5000,
                                   'brk_x brk_' + 'A' * 8])
def test_p7_a_non_ascii_or_oversized_bearer_value_is_a_401(token):
    b, calls = make_broker()
    issue(b)
    out, row = serve(b, request(token))
    assert row['status'] == 401 and calls == [] and out.startswith(b'HTTP/1.1 401')
