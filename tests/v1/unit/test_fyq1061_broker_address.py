"""fyq1061: a broker grant is read as the address ab5e7e9a made it (R1 of fyq1058).

Broker.issue returns the transport's address: the pipe transport answers the pipe's name.
The manager takes nothing else (a loopback URL included, ADR-0054 decision 3): it is a
binding refusal with the grant revoked, never a crash.
"""
from types import SimpleNamespace

import pytest

from archeus.core.application import executions as X
from archeus.core.execution import manager as M
from archeus.harnesses import base
from archeus.node import broker as B


PIPE = 'archeus.pv20.broker.core1.exe_1.1.ab12'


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


def test_the_pipe_name_is_the_grant_and_the_launch_binding_is_its_token_alone():
    m, log = manager(Grant(PIPE))
    got = m._broker_grant(ent(), account(), 1)
    assert got == ('brk_tok', PIPE, 'd' * 64)
    assert log == []
    assert base.BrokerLaunch(got[0]).env() == {
        'ANTHROPIC_BASE_URL': base.CLOSED_BASE_URL, 'ANTHROPIC_AUTH_TOKEN': 'brk_tok',
        'CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC': '1'}


@pytest.mark.parametrize('address', [
    'http://127.0.0.1:4321', r'\\.\pipe\archeus-exe_1-ab12', 'archeus.pv20.other', '', 4321, None])
def test_a_grant_at_any_other_address_is_refused_and_revoked(address):
    broker = Grant(address)
    m, log = manager(broker)
    assert m._broker_grant(ent(), account(), 1) is None
    assert log[0][0] is X.refuse and log[0][1]['stop_reason'] == 'binding'
    assert ('revoke', 'exe_1') in broker.log
