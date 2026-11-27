"""FYQ-418: the runtime ceiling stops an account whose usage or policy cannot be read
(owner answer 136/137/138, p11-design-gate §12.2), and still checks the other accounts."""

import contextlib
from types import SimpleNamespace

from archeus.core.application import executions as X
from archeus.core.domain import entities
from archeus.core.execution import manager as M
from archeus.core.execution.manager import ExecutionManager


def _ceilings(monkeypatch, accounts, policies, usage):
    """accounts: {id: harness}; policies: {id: allocation_pct or None}; usage: {id: reading}.
    Returns the (account, reason) stops the ceiling pass made."""
    monkeypatch.setattr(M.rows, 'get', lambda r, kind, id_: SimpleNamespace(entity=SimpleNamespace(
        id=id_, harness_id=accounts[id_], home_ref=None)))
    monkeypatch.setattr(M.rows, 'where', lambda r, kind, account_id: (
        [] if policies[account_id] is None
        else [SimpleNamespace(entity=SimpleNamespace(allocation_pct=policies[account_id]))]))
    stops = []
    m = ExecutionManager.__new__(ExecutionManager)
    m.db = SimpleNamespace(read=contextlib.nullcontext)
    m._do = lambda command, **kw: None
    m.usage = SimpleNamespace(read=lambda a: usage[a['id']])
    m._stop_account = lambda aid, reason, why: stops.append((aid, reason))
    m._ceilings([SimpleNamespace(account_id=a, state='RUNNING') for a in accounts])
    return stops


def test_an_account_whose_usage_cannot_be_read_is_stopped_as_usage_unreadable(monkeypatch):
    stops = _ceilings(monkeypatch, {'acc': 'fake'}, {'acc': 80}, {'acc': None})
    assert stops == [('acc', 'usage_unreadable')]


def test_an_account_with_no_finite_window_is_stopped_as_usage_unreadable(monkeypatch):
    stops = _ceilings(monkeypatch, {'acc': 'fake'}, {'acc': 80},
                      {'acc': {'windows': {'5h': float('nan')}}})
    assert stops == [('acc', 'usage_unreadable')]


def test_an_account_with_no_policy_is_stopped_as_policy_missing(monkeypatch):
    stops = _ceilings(monkeypatch, {'acc': 'fake'}, {'acc': None},
                      {'acc': {'windows': {'5h': 10.0}}})
    assert stops == [('acc', 'policy_missing')]


def test_a_broken_account_does_not_stop_the_check_of_the_others(monkeypatch):
    stops = _ceilings(monkeypatch, {'a_nopolicy': 'fake', 'b_unread': 'fake', 'c_breach': 'fake'},
                      {'a_nopolicy': None, 'b_unread': 80, 'c_breach': 80},
                      {'a_nopolicy': {'windows': {'5h': 10.0}}, 'b_unread': None,
                       'c_breach': {'windows': {'5h': 90.0}}})
    assert stops == [('a_nopolicy', 'policy_missing'), ('b_unread', 'usage_unreadable'),
                     ('c_breach', 'ceiling')]


def test_the_new_stop_reasons_are_known_and_uncharged():
    for reason in ('usage_unreadable', 'policy_missing'):
        assert reason in entities.STOP_REASONS
        assert reason in X.UNCHARGED
