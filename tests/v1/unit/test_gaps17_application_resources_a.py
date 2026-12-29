"""T-1553: gap probes for archeus/core/application/resources.py's account offers, registered
accounts, policy copy and ledger refresh (314-386). Adapters, feed, rows and ledgers are
faked; no database, network or clock (now is passed in).
"""

from types import SimpleNamespace

import pytest

from archeus.core.application import resources as R
from archeus.core.domain import entities

NOW = 1_700_000_000.0


def _entry(id_, harness='h', home_ref=None):
    return {'id': id_, 'ref': None, 'harness': harness, 'home_ref': home_ref}


class _Adapter:
    def __init__(self, id_, answer):
        self.id = id_
        self.answer = answer
        self.refs = []

    def capabilities(self, ref):
        self.refs.append(ref)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def test_account_offers_skip_uninstalled_or_unadapted():
    """resources.py:322-325: an account whose harness has no adapter, or whose harness is not
    installed, gets no models or usage_measures key and its adapter is not asked."""
    ad = _Adapter('h', SimpleNamespace(models=['m'], models_note='', usage_measures=[]))
    accounts = [_entry('a', harness='h'), _entry('b', harness='nope')]
    R._account_offers(accounts, [ad], [{'id': 'h', 'installed': False}])
    assert accounts == [_entry('a', harness='h'), _entry('b', harness='nope')]
    assert ad.refs == []


def test_account_offers_adapter_error_offers_nothing():
    """resources.py:329-332: an adapter that raises gives [], the error's type and message as
    the note, and no usage measures; the loop goes on to the next account."""
    bad = _Adapter('h', RuntimeError('boom'))
    ok = _Adapter('h', SimpleNamespace(models=['m2'], models_note='n', usage_measures=['x']))
    accounts = [_entry('a'), _entry('b')]
    bad.answer = RuntimeError('boom')
    R._account_offers(accounts[:1], [bad], [{'id': 'h', 'installed': True}])
    assert accounts[0]['models'] == [] and accounts[0]['models_note'] == 'RuntimeError: boom'
    assert accounts[0]['usage_measures'] == []
    R._account_offers(accounts[1:], [ok], [{'id': 'h', 'installed': True}])
    assert accounts[1]['models'] == [{'id': 'm2', 'tier': None, 'context_window': None}]


def test_account_offers_success_shape():
    """resources.py:333-334: success gives the models of the capabilities, its note, and the
    usage measures sorted."""
    ad = _Adapter('h', SimpleNamespace(models=['m1'], models_note='note',
                                       usage_measures={'b', 'a'}))
    accounts = [_entry('a')]
    R._account_offers(accounts, [ad], [{'id': 'h', 'installed': True}])
    assert accounts[0]['models'] == [{'id': 'm1', 'tier': None, 'context_window': None}]
    assert accounts[0]['models_note'] == 'note'
    assert accounts[0]['usage_measures'] == ['a', 'b']


def test_account_offers_asks_each_account_for_its_own_models():
    """resources.py:326-327: the adapter is asked for each account's own ref (its id and home),
    so one home never lends its models to another (C-22)."""
    ad = _Adapter('h', None)
    ad.answer = None

    def caps(ref):
        ad.refs.append(ref)
        return SimpleNamespace(models=[ref.home_ref], models_note='', usage_measures=[])
    ad.capabilities = caps
    accounts = [_entry('a', home_ref='/h1'), _entry('b', home_ref='/h2')]
    R._account_offers(accounts, [ad], [{'id': 'h', 'installed': True}])
    assert [m['id'] for m in accounts[0]['models']] == ['/h1']
    assert [m['id'] for m in accounts[1]['models']] == ['/h2']


@pytest.fixture
def registry(monkeypatch):
    s = SimpleNamespace(accounts=[], policies={}, feed_reading=None, stored=None,
                        ledger_calls=[])
    monkeypatch.setattr(R.rows, 'where', lambda conn, kind, **eq: [
        SimpleNamespace(entity=e) for e in (s.accounts if kind is entities.Account
                                            else s.policies.values())])
    monkeypatch.setattr(R, 'latest_usage', lambda conn, aid: s.stored)
    monkeypatch.setattr(R, 'ledger_totals', lambda conn, aid, today, now=None, counts=None: (
        s.ledger_calls.append((aid, today, now, counts)), {'id': aid})[1])
    monkeypatch.setattr(R.instants, 'ahead', lambda v, now_dt: {'at': v})
    s.feed = SimpleNamespace(read=lambda info: s.feed_reading)
    return s


def _account(id_, harness='h', home_ref=None):
    return SimpleNamespace(id=id_, harness_id=harness, home_ref=home_ref, label='L',
                           auth_kind='api', health='OK')


def _policy(account_id):
    fields = {f: 1 for f in R.POLICY_FIELDS}
    fields.update(account_id=account_id, budgets={'day': 5}, project_allow=['p'],
                  project_deny=['q'])
    return SimpleNamespace(**fields)


def test_registered_filters_by_harness(registry):
    """resources.py:347-348: only accounts of the listed harnesses are returned."""
    registry.accounts = [_account('a', 'h1'), _account('b', 'h2')]
    registry.policies = {'a': _policy('a'), 'b': _policy('b')}
    out, readings = R._registered(None, {'h1'}, registry.feed, NOW)
    assert [e['id'] for e in out] == ['a'] and readings == {}


def test_registered_feed_reading_wins_over_stored(registry):
    """resources.py:349-352: a truthy feed reading is recorded and used instead of the stored
    snapshot; a falsy one falls back to latest_usage."""
    registry.accounts = [_account('a')]
    registry.policies = {'a': _policy('a')}
    fed = {'windows': {'5h': 7}, 'resets_at': {}, 'observed_at': NOW, 'source': 'feed'}
    registry.feed_reading, registry.stored = fed, {'windows': {}, 'observed_at': 0,
                                                   'source': 'stored'}
    out, readings = R._registered(None, {'h'}, registry.feed, NOW)
    assert readings == {'a': fed} and out[0]['usage']['source'] == 'feed'
    registry.feed_reading = {}
    out, readings = R._registered(None, {'h'}, registry.feed, NOW)
    assert readings == {} and out[0]['usage']['source'] == 'stored'


def test_registered_usage_resets_and_age(registry):
    """resources.py:353-361: no reading gives usage None; resets map through instants.ahead,
    a non-dict resets gives {}; age_s is clamped at 0."""
    registry.accounts = [_account('a'), _account('b')]
    registry.policies = {'a': _policy('a'), 'b': _policy('b')}
    registry.stored = None
    out, _ = R._registered(None, {'h'}, registry.feed, NOW)
    assert out[0]['usage'] is None
    registry.stored = {'windows': {'5h': 1}, 'resets_at': 'soon', 'observed_at': NOW + 60,
                       'source': 's'}
    out, _ = R._registered(None, {'h'}, registry.feed, NOW)
    assert out[0]['usage']['resets_at'] == {} and out[0]['usage']['age_s'] == 0
    registry.stored = {'windows': {'5h': 1}, 'resets_at': {'5h': 'x'}, 'observed_at': NOW - 2.5,
                       'source': 's'}
    out, _ = R._registered(None, {'h'}, registry.feed, NOW)
    assert out[0]['usage']['resets_at'] == {'5h': {'at': 'x'}}
    assert out[0]['usage']['age_s'] == 2.5


def test_registered_entry_shape(registry):
    """resources.py:362-366: the entry's ref is home_ref or the id; registered is True, no
    refusal; its policy is the effective policy and its ledger the account's own totals."""
    registry.accounts = [_account('a', home_ref='/home'), _account('b')]
    registry.policies = {'a': _policy('a'), 'b': _policy('b')}
    out, _ = R._registered(None, {'h'}, registry.feed, NOW)
    first, second = out
    assert (first['ref'], second['ref']) == ('/home', 'b')
    assert first['registered'] is True and first['why_not'] is None
    assert first['policy'] == R.effective_policy(registry.policies['a'])
    assert first['ledger'] == {'id': 'a'}
    assert registry.ledger_calls[0][0:2] == ('a', R._iso(NOW)[:10])


def test_effective_policy_copies(registry):
    """resources.py:370-374: budgets, project_allow and project_deny are copies, so the caller
    cannot change the row through the policy it was given."""
    p = _policy('a')
    got = R.effective_policy(p)
    got['budgets']['day'] = 99
    got['project_allow'].append('z')
    got['project_deny'].append('z')
    assert (p.budgets, p.project_allow, p.project_deny) == ({'day': 5}, ['p'], ['q'])
    assert set(got) == set(R.POLICY_FIELDS)


def test_refresh_ledgers_registered_only(registry, monkeypatch):
    """resources.py:377-386: only registered entries get a fresh ledger, all read with one
    live_counts pass; the other entries and the rest of the snapshot are kept as they are."""
    counts = {'a': 'C'}
    monkeypatch.setattr(R, 'live_counts', lambda conn, today, now: counts)
    stale = {'id': 'b', 'registered': False, 'ledger': 'OLD'}
    snap = {'accounts': [{'id': 'a', 'registered': True, 'ledger': 'OLD'}, stale], 'other': 1}
    out = R.refresh_ledgers('CONN', snap, NOW)
    assert out['accounts'] == [{'id': 'a', 'registered': True, 'ledger': {'id': 'a'}}, stale]
    assert out['other'] == 1
    assert registry.ledger_calls == [('a', R._iso(NOW)[:10], NOW, counts)]
