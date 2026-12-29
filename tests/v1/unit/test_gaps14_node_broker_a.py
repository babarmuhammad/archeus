"""T-1484: gap probes for Broker.issue and Broker._issue (archeus/node/broker.py 302-378).

Ranked, denial first: the Core-instance and ceiling refusals, the limit and identity
checks, the upstream destination check, then the closed-broker error wrapping, then the
grant bookkeeping. Every seam is a fake transport; nothing binds a socket or starts a process.

Dropped: the bool-ceiling probe (broker.py:308-311), because no archeus caller builds
BrokerLimits from Core policy, so the path that would hand a bool in was not found; and the
close-between-create-and-pending probe (broker.py:339-355), already pinned by
test_a_close_between_the_pre_create_recheck_and_create_leaves_no_endpoint.
"""

import pytest

from archeus.core.domain import ids
from archeus.node import broker as B


class Transport:
    def __init__(self, on_launch=None):
        self.created, self.closed, self.launches = [], [], []
        self.on_launch = on_launch

    def create(self, name, principal):
        self.created.append((name, principal))
        return 'ep%d' % len(self.created)

    def cancel(self):
        pass

    def launch_bridge(self, endpoint, binding):
        self.launches.append(endpoint)
        if self.on_launch:
            return self.on_launch(endpoint, binding)
        return 4321

    def close(self, endpoint):
        self.closed.append(endpoint)


def binding(**kw):
    kw = dict(dict(core_instance='core1', execution_id=ids.new_id('execution'), process_seq=1,
                   principal='archeus.x', route_decision_id='rte_1', account_id='acc_1',
                   harness_id='claude_code', model='claude-x',
                   upstream=B.Upstream('https://api.example.com'),
                   limits=B.BrokerLimits(max_requests=3)), **kw)
    return B.BrokerBinding(**kw)


def broker(transport=None, limits=None):
    return B.Broker(core_instance='core1', live=lambda bd, d: True,
                    credentials=lambda bd: {}, limits=limits or B.BrokerLimits(max_requests=3),
                    upstream_of=lambda a: B.Upstream('https://api.example.com'),
                    transport=transport or Transport(),
                    resolve=lambda host, port: ['93.184.216.34'])


def test_a_binding_from_another_core_instance_is_refused_before_any_transport_call():
    t = Transport()
    b = broker(transport=t)
    with pytest.raises(B.Refused) as raised:
        b.issue(binding(core_instance='core2'))
    assert raised.value.status == 403
    assert t.created == [] and t.launches == [] and b._grants == {}


@pytest.mark.parametrize('where', ['core', 'binding'])
@pytest.mark.parametrize('ceiling', [0, -1, None, 2.0, '3'])
def test_a_request_ceiling_that_is_not_a_positive_int_refuses_403_for_core_or_binding(where, ceiling):
    t = Transport()
    if where == 'core':
        b = broker(transport=t, limits=B.BrokerLimits(max_requests=ceiling))
        bd = binding()
    else:
        b = broker(transport=t)
        bd = binding(limits=B.BrokerLimits(max_requests=ceiling))
    with pytest.raises(B.Refused) as raised:
        b.issue(bd)
    assert raised.value.status == 403
    assert t.created == [] and b._grants == {}


@pytest.mark.parametrize('field, value', [
    ('max_body', 1.0), ('max_body', 0), ('max_body', True),
    ('concurrent', 2.0), ('concurrent', -1),
    ('deadline_s', 0), ('deadline_s', -0.5), ('deadline_s', '60'),
])
def test_a_non_positive_or_wrong_typed_body_concurrency_or_deadline_refuses_403(field, value):
    t = Transport()
    b = broker(transport=t)
    limits = B.BrokerLimits(max_requests=3, **{field: value})
    with pytest.raises(B.Refused) as raised:
        b.issue(binding(limits=limits))
    assert raised.value.status == 403
    assert t.created == [] and b._grants == {}


@pytest.mark.parametrize('field', ['principal', 'execution_id', 'account_id', 'harness_id', 'model'])
@pytest.mark.parametrize('value', ['', None, 7])
def test_a_binding_identity_field_that_is_empty_or_not_a_str_refuses_403(field, value):
    t = Transport()
    b = broker(transport=t)
    with pytest.raises(B.Refused) as raised:
        b.issue(binding(**{field: value}))
    assert raised.value.status == 403
    assert t.created == [] and b._grants == {}


def test_an_upstream_that_is_not_https_is_refused_before_create_and_leaves_no_pending_entry():
    t = Transport()
    b = broker(transport=t)
    with pytest.raises(B.Refused):
        b.issue(binding(upstream=B.Upstream('http://api.example.com')))
    assert t.created == [] and b._pending == {} and b._issuing == []


def test_a_closed_broker_that_fails_inside_issue_raises_broker_closed_chained_from_the_error():
    boom = OSError('the listener died during launch')

    def launch_then_close(endpoint, bd):
        b.close()
        raise boom

    t = Transport(on_launch=launch_then_close)
    b = broker(transport=t)
    with pytest.raises(B.BrokerClosed) as raised:
        b.issue(binding())
    assert raised.value.__cause__ is boom
    assert set(t.closed) == {'ep1'} and b._grants == {} and b._pending == {} and b._issuing == []


def test_the_pending_endpoint_is_registered_while_launch_bridge_runs():
    seen = []

    def launching(endpoint, bd):
        seen.append(list(b._pending.values()))
        return 4321

    t = Transport(on_launch=launching)
    b = broker(transport=t)
    b.issue(binding())
    assert seen == [['ep1']]
    assert b._pending == {}


def test_a_grant_for_one_execution_leaves_another_executions_grant_and_endpoint_alone():
    t = Transport()
    b = broker(transport=t)
    _, d_other, _, _ = b.issue(binding())
    b.issue(binding())
    assert t.closed == []
    assert b._grants[d_other]['endpoint'] == 'ep1'
    assert len(b._grants) == 2


def test_the_pipe_name_carries_core_values_and_the_principal_is_the_binding_principal():
    t = Transport()
    b = broker(transport=t)
    bd = binding(principal='archeus.pinned', process_seq=7)
    b.issue(bd)
    name, principal = t.created[0]
    assert principal == 'archeus.pinned'
    assert name.startswith('archeus.pv20.broker.core1.%s.7.' % bd.execution_id)


def test_issue_returns_a_token_whose_digest_keys_the_grant_and_whose_port_is_reachable():
    t = Transport()
    b = broker(transport=t)
    bd = binding()
    token, d, endpoint, port = b.issue(bd)
    assert d == B.digest(token) and d in b._grants
    assert (endpoint, port) == ('ep1', 4321)
    assert b._grants[d]['binding'] is bd
    assert b.reach(bd.execution_id) == 4321
