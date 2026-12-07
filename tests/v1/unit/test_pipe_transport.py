"""ADR-0054 slice 2: archeus/node/pipe_transport.py behind the broker's transport seam.
Every OS call (create pipe, close pipe, launch bridge, accept, client PID) is a fake; no
pipe is opened, no process is launched, no ACL is touched."""

import io

import pytest

from archeus.node import broker as B
from archeus.node import pipe_transport as P

KEY = 'sk-ant-api03-' + 'K' * 24


class Fakes:
    def __init__(self):
        self.created, self.closed, self.launched = [], [], []

    def create_pipe(self, name):
        self.created.append(name)
        return 'h%d' % len(self.created)

    def close_pipe(self, handle):
        self.closed.append(handle)

    def launch(self, name, binding):
        self.launched.append((name, binding.execution_id))

    def accept(self, handle):
        return ('conn', handle)

    def client_pid(self, conn):
        return 4321


def transport(f=None):
    f = f or Fakes()
    return P.PipeTransport(create_pipe=f.create_pipe, close_pipe=f.close_pipe,
                           launch=f.launch, accept=f.accept, client_pid=f.client_pid), f


def binding(**over):
    base = dict(core_instance='core1', execution_id='exe_1', process_seq=1, principal='pr_1',
                route_decision_id='rd_1', account_id='acc_1', harness_id='claude',
                model='m1', upstream=B.Upstream('https://api.example.invalid'),
                limits=B.BrokerLimits(max_requests=5))
    base.update(over)
    return B.BrokerBinding(**base)


def _no_send(*a, **k):
    raise AssertionError('the upstream was called')


def broker_on(t):
    return B.Broker(core_instance='core1', live=lambda b, d: True,
                    credentials=lambda b: {'x-api-key': KEY},
                    upstream_of=lambda acc: None, limits=B.BrokerLimits(max_requests=5),
                    transport=t, resolve=lambda h, p: ['93.184.216.34'],
                    send=_no_send, audit=None)


def _request(token, body=b'{"model": "m1"}'):
    lines = ['POST /v1/messages HTTP/1.1', 'Authorization: Bearer ' + token,
             'Content-Type: application/json', 'Content-Length: %d' % len(body)]
    return ('\r\n'.join(lines) + '\r\n\r\n').encode('latin-1') + body


@pytest.mark.parametrize('name', [
    'archeus.x:5000', 'localhost', 'localhost:5000', '127.0.0.1', '10.0.0.7',
    '5000', '[::1]:80', '',
])
def test_the_transport_refuses_a_tcp_shaped_name_before_any_pipe_is_created(name):
    t, f = transport()
    with pytest.raises(B.BrokerUnavailable):
        t.create(name, 'archeus.x')
    assert f.created == []


def test_a_pipe_name_is_accepted_and_the_address_handed_back_is_the_pipe_name():
    t, f = transport()
    b = broker_on(t)
    token, _, endpoint, address = b.issue(binding())
    assert f.created == [address] and address.startswith('archeus.pv20.broker.core1.exe_1.')
    assert not address.replace('.', '').isdigit() and ':' not in address
    assert b.reach('exe_1') == address
    assert f.launched == [(address, 'exe_1')]


def test_cancel_and_close_drain_every_endpoint_and_a_second_close_is_harmless():
    t, f = transport()
    a = t.create('archeus.a', 'archeus.x')
    c = t.create('archeus.c', 'archeus.x')
    t.close(a)
    assert f.closed == ['h1']
    t.cancel()
    assert f.closed == ['h1', 'h2']
    t.close(c)
    t.cancel()
    assert f.closed == ['h1', 'h2']


def test_revoking_a_grant_closes_its_endpoint_and_its_token_is_refused_after():
    t, f = transport()
    b = broker_on(t)
    token, _, endpoint, _ = b.issue(binding())
    assert b.revoke('exe_1') == 1
    assert f.closed == ['h1']
    out = io.BytesIO()
    b.serve(io.BytesIO(_request(token)), out.write, 'pr_1', endpoint)
    assert out.getvalue().startswith(b'HTTP/1.1 401')


def test_a_grant_issued_at_endpoint_a_is_refused_at_endpoint_b():
    t, f = transport()
    b = broker_on(t)
    token, _, endpoint_a, _ = b.issue(binding())
    endpoint_b = t.create('archeus.other', 'archeus.x')
    out = io.BytesIO()
    b.serve(io.BytesIO(_request(token)), out.write, 'pr_1', endpoint_b)
    assert out.getvalue().startswith(b'HTTP/1.1 403')
    assert endpoint_a is not endpoint_b


# OWNER: the pipe grant (principal's AppContainer SID, explicit access mask) never reaches the
# factory. Fakes.create_pipe(name) is pinned above, and no principal-to-SID mapping exists yet.
# Recommendation: the factory takes (name, sid, mask), and the SID comes from the AppContainer
# profile Core creates for the execution. Strict xfail until the owner picks that design.
@pytest.mark.xfail(strict=True, reason='OWNER: pipe factory gets no SID and no access mask')
def test_the_pipe_factory_receives_the_grant_sid_and_an_explicit_access_mask():
    granted = []
    t = P.PipeTransport(create_pipe=lambda name, *grant: granted.append((name, grant)) or 'h1',
                        close_pipe=lambda h: None, launch=lambda n, b: None,
                        accept=lambda h: ('conn', h), client_pid=lambda c: 4321)
    t.create('archeus.pv20.broker.core1.exe_1.abc', 'pr_1')
    name, grant = granted[0]
    assert len(grant) == 2
    assert grant[0].startswith('S-1-15-2-')
    assert grant[1] == 0x120116 | 0x120089
