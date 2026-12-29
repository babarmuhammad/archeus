import dataclasses
import io

import pytest

from archeus.core.domain import ids
from archeus.node import broker as B

BODY = b'{"model":"claude-x","messages":[{"role":"user","content":"hi"}]}'
KEY = 'sk-ant-api03-UPSTREAM-SECRET'
POLICY = B.BrokerLimits(max_requests=1, max_body=1024, concurrent=2, deadline_s=60.0)


class _Transport:
    def create(self, name, principal):
        return 'ep'

    def cancel(self):
        pass

    def launch_bridge(self, endpoint, binding):
        return 4321

    def close(self, endpoint):
        pass


class _Resp:
    status, reason = 200, 'OK'

    def getheaders(self):
        return []

    def read1(self, n):
        return b''

    def read(self, n):
        return b''


def _binding(**kw):
    base = dict(core_instance='core1', execution_id=ids.new_id('execution'), process_seq=1,
                principal='archeus.x', route_decision_id='rte_1', account_id='acc_1',
                harness_id='claude_code', model='claude-x',
                upstream=B.Upstream('https://api.example.com'), limits=POLICY)
    return B.BrokerBinding(**{**base, **kw})


def _broker(live, sent, limits=POLICY):
    return B.Broker(core_instance='core1', live=live,
                    credentials=lambda bd: {'x-api-key': KEY},
                    upstream_of=lambda a: B.Upstream('https://api.example.com'),
                    limits=limits, transport=_Transport(),
                    resolve=lambda host, port: ['93.184.216.34'],
                    send=lambda *a: sent.append(a) or _Resp())


def _request(token):
    head = ('POST /v1/messages HTTP/1.1\r\nHost: 127.0.0.1:4321\r\n'
            'Authorization: Bearer %s\r\nContent-Length: %d\r\n\r\n' % (token, len(BODY)))
    return io.BytesIO(head.encode('latin-1') + BODY)


def test_grant_that_dies_during_body_intake_never_reaches_the_provider():
    sent, answers = [], iter([True])
    b = _broker(lambda bd, d: next(answers, False), sent)
    token, d, ep, port = b.issue(_binding())
    out = []
    row = b.serve(_request(token), out.append, 'archeus.x')
    assert sent == []
    assert row['status'] == 401


@pytest.mark.parametrize('field, value', [
    ('max_requests', 100), ('max_body', 1 << 20), ('concurrent', 9), ('deadline_s', 3600.0)])
def test_binding_ceiling_above_core_policy_is_refused_at_issue(field, value):
    b = _broker(lambda bd, d: True, [])
    bd = _binding(limits=dataclasses.replace(POLICY, **{field: value}))
    with pytest.raises(B.Refused) as err:
        b.issue(bd)
    assert err.value.status == 403
    assert b.reach(bd.execution_id) is None


def test_binding_at_core_policy_is_issued():
    b = _broker(lambda bd, d: True, [])
    bd = _binding()
    token, d, ep, port = b.issue(bd)
    assert b.reach(bd.execution_id) == port
