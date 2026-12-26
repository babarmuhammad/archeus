"""fyq1061: a broker grant is read as the address ab5e7e9a made it (R1 of fyq1058).

Broker.issue returns the transport's address: the loopback transport answers
http://127.0.0.1:<port>. The manager takes the port from it; anything else (a pipe name)
is a binding refusal with the grant revoked, never a crash.
"""
from types import SimpleNamespace

import pytest

from archeus.core.application import executions as X
from archeus.core.execution import manager as M
from archeus.harnesses import base
from archeus.node import broker as B


class Grant:
    def __init__(self, address):
        self.address, self.calls, self.log = address, [], []
        self.core_instance, self.limits = 'core1', B.BrokerLimits(max_requests=5)

    def upstream_of(self, account_id):
        return B.Upstream('https://api.example.com')

    def issue(self, binding):
        self.calls.append(binding.execution_id)
        return 'brk_tok', 'd' * 64, 'ep', self.address

    def revoke(self, execution_id):
        self.log.append(('revoke', execution_id))


def manager(broker):
    log = []
    m = M.ExecutionManager.__new__(M.ExecutionManager)
    m.broker = broker
    m._do = lambda command, **kw: log.append((command, kw))
    return m, log


def ent():
    return SimpleNamespace(id='exe_1', harness_id='claude_code', account_id='acc_1',
                           route_decision_id='rte_1', model='claude-x')


def account():
    return SimpleNamespace(entity=SimpleNamespace(auth_kind='api_key'))


def test_loopback_grant_address_gives_the_bridge_port():
    m, log = manager(Grant('http://127.0.0.1:4321'))
    got = m._broker_grant(ent(), account(), 1)
    assert got == ('brk_tok', 4321, 'd' * 64)
    assert log == []
    base.BrokerLaunch(got[1], got[0])


@pytest.mark.parametrize('address', [
    r'\\.\pipe\archeus-exe_1-ab12', 'http://[::1]:4321', 'http://127.0.0.1:4321/x',
    'https://127.0.0.1:4321', 'http://127.0.0.1', 'http://127.0.0.1:0', 4321])
def test_a_grant_at_any_other_address_is_refused_and_revoked(address):
    broker = Grant(address)
    m, log = manager(broker)
    assert m._broker_grant(ent(), account(), 1) is None
    assert log[0][0] is X.refuse and log[0][1]['stop_reason'] == 'binding'
    assert ('revoke', 'exe_1') in broker.log
