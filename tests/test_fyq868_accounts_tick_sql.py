"""fyq868 (T-9417 #3): accounts_tick decodes every execution row on each tick.

The fix is a SQL filter on the promoted `state` column. It is held back because the
existing unit fakes pin the call shape: test_gaps11's Tx.where(cls) takes no predicate
and test_r52_t2222 F5 allows one executions scan per tick. OWNER: choose whether the
fakes change (then this probe becomes a plain test) or the read stays as it is.
"""

from types import SimpleNamespace

import pytest

from archeus.core.application import executions as X
from archeus.core.domain import entities

NOW = 1_800_000_000.0


class _Tx:
    def __init__(self, executions):
        self.executions = executions
        self.returned = 0

    def where(self, cls, **eq):
        if cls is entities.Account:
            return [SimpleNamespace(entity=SimpleNamespace(
                id='acc_1', health='AVAILABLE', limited_until=None), updated_at='2000-01-01T00:00:00+00:00')]
        got = [e for e in self.executions
               if all(getattr(e.entity, k) == v for k, v in eq.items())]
        self.returned += len(got)
        return got

    def listed(self, cls, **eq):
        return self.where(cls, **eq)


def _row(state, ended_at):
    return SimpleNamespace(entity=SimpleNamespace(
        account_id='acc_1', state=state, failure='resource', ended_at=ended_at))


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: accounts_tick reads every execution row (executions.py:1183); a state filter '
    'needs tests/v1/unit/test_gaps11 Tx.where and test_r52_t2222 F5 changed'))
def test_accounts_tick_decodes_only_ended_executions():
    ended = '2026-12-06T00:00:00+00:00'
    executions = [_row('ENDED_ERROR', ended)] + [_row('RUNNING', None) for _ in range(50)]
    tx = _Tx(executions)
    X.accounts_tick(tx, actor='a', now=NOW)
    assert tx.returned <= 1, tx.returned
