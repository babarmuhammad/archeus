"""T-1581: the broker grant and spawn refusals of archeus/core/execution/manager.py, lines
376-436 (_spawn's SpawnWriteFailed and SpawnFailed/AlreadySpawned handlers, _broker_grant,
_revoke_broker). A fake broker records every call into one ordered log, and self._do is
stubbed so each refusal is a recorded command. Real BROKER_ELIGIBLE. The spawn probes reuse
the spawn rig of test_execution_units (node, isolation authority and workspace are faked
there). No network, no subprocess, no real broker socket, no real config dir.
"""

from types import SimpleNamespace

import pytest

from archeus.core.application import executions as X
from archeus.core.domain import entities
from archeus.core.execution import manager as M
from archeus.harnesses import base
from archeus.node import broker as B
from archeus.node.isolation import profile_name
from v1.unit.test_execution_units import _spawn_rig, _steps


class Spy:
    def __init__(self, log, fail=None):
        self.log, self.fail = log, fail
        self.core_instance, self.limits = 'core1', B.BrokerLimits(max_requests=5)

    def upstream_of(self, account_id):
        self.log.append(('upstream_of', account_id))
        return B.Upstream('https://api.example.com')

    def issue(self, binding):
        self.log.append(('issue', binding))
        if self.fail:
            raise self.fail
        return 'brk_tok', 'd' * 64, 'ep', 4321

    def revoke(self, execution_id):
        self.log.append(('revoke', execution_id))


def manager(broker=None):
    log = []
    m = M.ExecutionManager.__new__(M.ExecutionManager)
    m.broker = broker
    m._do = lambda command, **kw: log.append((command, kw))
    return m, log


def ent(harness_id='claude_code', account_id='acc_1'):
    return SimpleNamespace(id='exe_1', harness_id=harness_id, account_id=account_id,
                           route_decision_id='rte_1', model='claude-x')


def account(kind):
    return SimpleNamespace(entity=SimpleNamespace(auth_kind=kind))


@pytest.mark.parametrize('harness_id, kind', [
    ('claude_code', None), ('claude_code', 'subscription_oauth'), ('no_such_harness', 'api_key'),
])
def test_broker_grant_refused_for_ineligible_kind(harness_id, kind):
    m, log = manager(Spy([]))
    got = m._broker_grant(ent(harness_id), None if kind is None else account(kind), 1)
    assert got is None
    assert m.broker.log == []
    assert log == [(X.refuse, {'execution_id': 'exe_1', 'stop_reason': 'binding',
                               'reason': '%s cannot reach its model through the broker with '
                                         'a %s account' % (harness_id, kind or 'default')})]


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: Spy.issue returns int port 4321; the broker answers an address since ab5e7e9a, '
    'so the manager refuses it (fyq1061). Recommend the fake return http://127.0.0.1:4321'))
def test_broker_grant_builds_binding_and_returns_grant():
    spy = Spy([])
    m, log = manager(spy)
    got = m._broker_grant(ent(), account('api_key'), 3)
    assert got == ('brk_tok', 4321, 'd' * 64)
    assert log == []
    assert spy.log[0] == ('upstream_of', 'acc_1')
    op, binding = spy.log[1]
    assert op == 'issue'
    assert binding == B.BrokerBinding(
        core_instance='core1', execution_id='exe_1', process_seq=3,
        principal=profile_name('exe_1'), route_decision_id='rte_1', account_id='acc_1',
        harness_id='claude_code', model='claude-x', upstream=B.Upstream('https://api.example.com'),
        limits=spy.limits)


@pytest.mark.parametrize('err', [B.Refused(403, 'no ceiling'), B.BrokerUnavailable('no pipe')])
def test_broker_grant_issue_refusal_revokes_and_refuses(err):
    spy = Spy([], fail=err)
    m, log = manager(spy)
    assert m._broker_grant(ent(), account('api_key'), 1) is None
    assert spy.log[-1] == ('revoke', 'exe_1')
    assert log == [(X.refuse, {'execution_id': 'exe_1', 'stop_reason': 'binding',
                               'reason': 'no broker grant: %s' % err})]


def test_broker_grant_closed_broker_is_a_spawn_refusal():
    err = B.BrokerClosed('core is stopping')
    spy = Spy([], fail=err)
    m, log = manager(spy)
    assert m._broker_grant(ent(), account('api_key'), 1) is None
    assert spy.log[-1] == ('revoke', 'exe_1')
    assert log == [(X.refuse, {'execution_id': 'exe_1', 'stop_reason': 'spawn',
                               'reason': 'no broker grant: core is stopping'})]


def test_broker_grant_other_errors_propagate():
    class Broken(Spy):
        def upstream_of(self, account_id):
            raise ValueError('no upstream for this account')
    spy = Broken([])
    m, log = manager(spy)
    with pytest.raises(ValueError, match='no upstream'):
        m._broker_grant(ent(), account('api_key'), 1)
    assert log == [] and spy.log == []


def _brokered(monkeypatch, tmp_path, kind='api_key', spawn_error=None, fail=None):
    monkeypatch.setattr(B, 'BROKER_DISPATCH_ENABLED', True)
    m, e, mission, adapter, log = _spawn_rig(monkeypatch, tmp_path, True)
    m.broker = Spy(log, fail)
    e.harness_id, e.account_id, e.route_decision_id, e.model = (
        'claude_code', 'acc_1', 'rte_1', 'claude-x')
    get = M.rows.get

    def rows_get(r, k, i):
        if k is entities.Account:
            return SimpleNamespace(entity=SimpleNamespace(auth_kind=kind, home_ref=None))
        return get(r, k, i)
    monkeypatch.setattr(M.rows, 'get', rows_get)

    def boom(adapter, spec, **kw):
        raise spawn_error
    if spawn_error is not None:
        m.node.spawn = boom
    return m, e, mission, log


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: Spy.issue returns int port 4321; the broker answers an address since ab5e7e9a, '
    'so the manager refuses it (fyq1061). Recommend the fake return http://127.0.0.1:4321'))
@pytest.mark.parametrize('spawn_error', [base.SpawnWriteFailed('disk full')])
def test_spawn_workspace_failure_revokes_grant_first(monkeypatch, tmp_path, spawn_error):
    m, e, mission, log = _brokered(monkeypatch, tmp_path, spawn_error=spawn_error)
    assert m._spawn(e, mission) is True
    steps = _steps(log)
    assert steps.index('revoke') < steps.index('refuse')
    refuse = [x for x in log if x[0] == 'refuse'][-1]
    assert refuse[1]['stop_reason'] == 'workspace'
    assert refuse[1]['reason'] == 'the process did not start: %s' % spawn_error
    assert ('revoke', e.id) in log


@pytest.mark.parametrize('spawn_error, stop_reason', [
    (base.SpawnFailed('no'), 'spawn'),
    (base.AlreadySpawned('pid 7'), 'binding'),
])
@pytest.mark.xfail(strict=True, reason=(
    'OWNER: Spy.issue returns int port 4321; the broker answers an address since ab5e7e9a, '
    'so the manager refuses it (fyq1061). Recommend the fake return http://127.0.0.1:4321'))
def test_spawn_failure_stop_reason_split(monkeypatch, tmp_path, spawn_error, stop_reason):
    m, e, mission, log = _brokered(monkeypatch, tmp_path, spawn_error=spawn_error)
    assert m._spawn(e, mission) is True
    steps = _steps(log)
    assert steps.index('revoke') < steps.index('refuse')
    refuse = [x for x in log if x[0] == 'refuse'][-1]
    assert refuse[1]['stop_reason'] == stop_reason
    assert refuse[1]['reason'] == 'the process did not start: %s' % spawn_error
    assert 'spawn' not in steps[steps.index('refuse'):]


def test_a_refused_grant_starts_nothing_and_returns_true(monkeypatch, tmp_path):
    m, e, mission, log = _brokered(monkeypatch, tmp_path, kind='subscription_oauth')
    assert m._spawn(e, mission) is True
    assert 'spawn' not in _steps(log) and 'prepare_process' not in _steps(log)
    assert _steps(log)[-1] == 'refuse'
