"""T-412 · hand-mutant pins on archeus/node/broker.py: tests that fail on wrong code.

A reading of every existing broker test file against the twenty most security-relevant
conditions of broker.py found three that no existing test would notice broken. Each pin
below fails when the condition it names is inverted, removed or loosened; everything the
table judged COVERED is cited in the card report, not repeated here.

1. broker.py:570 `300 <= resp.status < 400` - the redirect window is only sampled inside
   it (301, 302, 307, 308 elsewhere). Loosening the lower bound to `301 <=` relays an
   upstream 300, and loosening the upper bound to `<= 400` answers an upstream 399 or a
   relayed 400 with a local 502; no existing test reads either edge.
2. broker.py:587 `resp.status >= 400` - the error-body window is only sampled at 500,
   503 and 529. `>= 401` (or `>= 499`) turns an upstream 400 or 499 into a relayed
   200-style stream without the error body's Content-Length; nothing existing notices.
3. broker.py:273 `not _attest._finite(now) or not _attest._finite(self._end) or now >
   self._end` - a NaN clock passes `now > self._end` (NaN compares False against every
   number) and an infinite end never fires the overrun, so deleting either guard leaves
   every existing 408 test passing.

Fakes only, copied so this file stands on its own: an in-memory transport, a scripted
`send`, a resolver lambda, a clock lambda. No socket, no native operation, no network,
no sleep, no reliance on case sensitivity or on any localized OS error text.
"""

import io

import pytest

from archeus.core.domain import ids
from archeus.node import broker as B

MODEL = 'claude-x'
UPSTREAM_KEY = 'sk-' + 'ant-' + 'api03-' + 'UPSTREAM-' + 'SECRET'
BODY = b'{"model":"claude-x","messages":[{"role":"user","content":"hi"}]}'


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


def binding(**kw):
    kw = dict(dict(core_instance='core1', execution_id=ids.new_id('execution'), process_seq=1,
                   principal='archeus.x', route_decision_id='rte_1', account_id='acc_1',
                   harness_id='claude_code', model=MODEL,
                   upstream=B.Upstream('https://api.upstream.invalid'),
                   limits=B.BrokerLimits(max_requests=3)), **kw)
    return B.BrokerBinding(**kw)


def broker(send):
    calls = []

    def counting_send(up, addrs, method, path, headers, body, timeout):
        calls.append((up, addrs, method, path, dict(headers), body))
        return send()

    b = B.Broker(core_instance='core1', live=lambda bd, d: True,
                 credentials=lambda bd: {'x-api-key': UPSTREAM_KEY},
                 upstream_of=lambda a: B.Upstream('https://api.upstream.invalid'),
                 transport=Transport(), resolve=lambda host, port: ['93.184.216.34'],
                 send=counting_send, limits=B.BrokerLimits(max_requests=3))
    return b, calls


def issued(b):
    token, _d, _endpoint, _port = b.issue(binding())
    return token


def request(token, body=BODY):
    lines = ['POST /v1/messages HTTP/1.1', 'Host: 127.0.0.1:4321',
             'Authorization: Bearer %s' % token, 'Content-Length: %d' % len(body)]
    return io.BytesIO(('\r\n'.join(lines) + '\r\n\r\n').encode('latin-1') + body)


def serve(b, data, principal='archeus.x'):
    out = []
    row = b.serve(data, out.append, principal)
    return b''.join(out), row


# ── pin 1: the redirect window broker.py:570 closes at exactly 300 and 400 ──

@pytest.mark.parametrize('status', [299, 300, 301, 399],
                         ids=['below', 'lower', 'inner', 'upper'])
def test_the_redirect_window_is_closed_at_both_edges(status):
    marker = b'BODY-%d-MARKER' % status
    b, calls = broker(lambda: Resp(status=status, reason='Moved',
                                   headers=[('Location', 'http://nowhere.invalid/'),
                                            ('content-type', 'application/json')],
                                   chunks=[marker]))
    token = issued(b)
    out, row = serve(b, request(token))
    assert len(calls) == 1                              # the upstream was asked once
    assert out.count(b'HTTP/1.1') == 1                  # and one answer came back
    if 300 <= status < 400:                             # the window: a local 502, never followed
        assert row['status'] == 502 and row['bytes_out'] == 0
        assert out == B.wire.local_reply(502, 'Bad Gateway')
        assert b'nowhere.invalid' not in out and marker not in out
    else:                                               # outside it: the status is relayed as-is
        assert row['status'] == status and out.startswith(b'HTTP/1.1 %d' % status)
        assert marker in out


# ── pin 2: the error-body window broker.py:587 opens at exactly 400 ──

@pytest.mark.parametrize('status', [400, 404, 499], ids=['lower', 'inner', 'above'])
def test_every_upstream_answer_at_or_above_four_hundred_arrives_as_an_error_body(status):
    text = b'{"type":"error","error":{"type":"bad_gateway_%d"}}' % status
    b, calls = broker(lambda: Resp(status=status, reason='Error',
                                   headers=[('content-type', 'application/json')],
                                   chunks=[text]))
    token = issued(b)
    out, row = serve(b, request(token))
    assert len(calls) == 1 and row['status'] == status and row['bytes_out'] == len(text)
    head, _, body = out.partition(b'\r\n\r\n')
    assert body == text                                 # relayed whole, exactly once
    assert b'Content-Length: %d' % len(text) in head    # the error body's own framing
    assert head.count(b'HTTP/1.1') == 1


# ── pin 3: the read-deadline guard broker.py:273 refuses what is no number ──

class _Peer:
    """A pipe end whose every read completes: only the clock can refuse it."""

    def __init__(self):
        self.payload = b'POST /v1/messages HTTP/1.1\r\n'
        self.reads = 0

    def readline(self, n):
        self.reads += 1
        return self.payload

    def read(self, n):
        self.reads += 1
        return self.payload


@pytest.mark.parametrize('clock, end, served', [
    (float('nan'), 10.0, False),                        # nan > end is False: only _finite stops it
    ('5.0', 10.0, False),                               # a string clock compares only if unguarded
    (1.0, float('inf'), False),                         # an infinite end can never be passed
    (1.0, 10.0, True),                                  # the sane clock is served
    (10.0, 10.0, True),                                 # exactly at the end is not past it
    (10.5, 10.0, False),                                # one read past it is
], ids=['nan-clock', 'text-clock', 'inf-end', 'sane', 'at-end', 'past-end'])
def test_the_read_deadline_refuses_every_clock_that_is_no_number_or_past_end(clock, end,
                                                                              served):
    peer = _Peer()
    d = B._Deadline(peer, lambda: clock, end)
    if served:
        assert d.readline(100) == peer.payload and d.read(100) == peer.payload
        assert peer.reads == 2
    else:
        with pytest.raises(B.Refused) as raised:
            d.readline(100)
        assert raised.value.status == 408
        with pytest.raises(B.Refused) as raised:
            d.read(100)
        assert raised.value.status == 408


def test_a_deadline_check_is_made_on_every_read_of_one_head():
    # the guard runs per read, not once: the third read of a head that outstays the
    # deadline is refused even though the first two arrived in time
    now = [1.0]

    class _Stills(_Peer):
        def readline(self, n):
            self.reads += 1
            if self.reads == 3:
                now[0] = 11.0
            return self.payload

    peer = _Stills()
    d = B._Deadline(peer, lambda: now[0], 10.0)
    assert d.readline(100) == peer.payload          # in time: relayed
    assert d.readline(100) == peer.payload
    with pytest.raises(B.Refused) as raised:        # the third read outstayed the end
        d.readline(100)
    assert raised.value.status == 408
