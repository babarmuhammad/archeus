"""Q103 (owner, 20 Nov): a registered account with no ResourcePolicy row reports
why_not='policy_missing' and stays out of routing, instead of raising KeyError in
_registered (resources.py) or ValueError in account_view."""

from types import SimpleNamespace

import pytest

from archeus.core.application import resources as R
from archeus.core.domain import entities

NOW = 1_700_000_000.0


@pytest.fixture
def store(monkeypatch):
    s = SimpleNamespace(accounts=[], policies={}, stored=None)
    monkeypatch.setattr(R.rows, 'where', lambda conn, kind, **eq: [
        SimpleNamespace(entity=e) for e in (s.accounts if kind is entities.Account
                                            else s.policies.values())])
    monkeypatch.setattr(R, 'latest_usage', lambda conn, aid: s.stored)
    monkeypatch.setattr(R, 'ledger_totals', lambda conn, aid, today, now=None, counts=None: {'id': aid})
    monkeypatch.setattr(R.instants, 'ahead', lambda v, now_dt: {'at': v})
    s.feed = SimpleNamespace(read=lambda info: None)
    return s


def _account(id_):
    return SimpleNamespace(id=id_, harness_id='h', home_ref=None, label='L', auth_kind='api',
                           health='OK')


@pytest.mark.xfail(strict=True, reason='resources.py:411 _registered calls effective_policy('
                   'policies[a.id]) with no policy row: KeyError; a registered account without a '
                   'ResourcePolicy must report why_not=policy_missing (Q103)')
def test_fyq216_q103_registered_without_policy_reports_policy_missing(store):
    store.accounts = [_account('a')]
    out, _ = R._registered(None, {'h'}, store.feed, NOW)
    assert out[0]['why_not'] == 'policy_missing'
    assert out[0]['registered'] is False and out[0]['policy'] is None


@pytest.mark.xfail(strict=True, reason='resources.py:931 account_view unpacks '
                   '(p,) = rows.where(ResourcePolicy): ValueError for a registered account with no '
                   'policy row; it must report why_not=policy_missing (Q103)')
def test_fyq216_q103_account_view_without_policy_reports_policy_missing(store):
    store.accounts = [_account('a')]
    row = SimpleNamespace(entity=store.accounts[0])
    got = R.account_view(None, row, work=[], now=NOW, counts={})
    assert got['why_not'] == 'policy_missing' and got['policy'] is None
