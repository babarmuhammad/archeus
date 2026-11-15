"""T-2105 (P20): probes of archeus/core/routing/router.py and usage.py that the existing
routing suites leave open: non-finite and empty readings, a non-finite budget, duplicate
and unknown preference entries, the decision's fields as a leak surface, the order of
the candidates, and a negative provider percentage that the router reads as free
capacity. In-memory snapshots only: no Core, no harness, no process, no network.
"""

import json

import pytest

from archeus.core.routing import router as R
from v1.unit.test_routing_units import acct, harness, snap, steps, task


def _ledger():
    return {'tokens_today': 0, 'cost_today': 0, 'running': 0,
            'complete': {'tokens': True, 'cost': True}}


@pytest.mark.parametrize('usage', [None, {}, {'windows': None}, {'windows': {}}],
                         ids=['none', 'empty', 'windows_none', 'windows_empty'])
def test_a_reading_with_no_window_is_unknown_and_divides_nothing(usage):
    assert R.worst(usage) is None


def test_a_nan_window_is_unknown_and_an_infinite_one_is_exhausted():
    assert R.worst({'windows': {'5h': float('nan')}}) is None
    d = R.route(task(), snap([harness('h')], [acct('acc_a', 'h', usage=float('inf'))]))
    assert d['result'] != 'selected'
    assert steps(d) == {'acc_a': 'health'}


@pytest.mark.parametrize('value', [float('nan'), float('inf')], ids=['nan', 'inf'])
def test_a_non_finite_budget_stops_the_account_instead_of_being_skipped(value):
    a = acct('acc_a', 'h', budgets={'tokens_per_day': value})
    a['ledger'] = _ledger()
    d = R.route(task(), snap([harness('h')], [a]))
    assert d['result'] != 'selected'
    assert steps(d) == {'acc_a': 'allocation'}
    assert 'budget reached: tokens_per_day' in next(
        c['reason'] for c in d['candidates'] if c['resource'] == 'acc_a')


@pytest.mark.parametrize('pct', [-40.0, float('-inf')], ids=['negative', 'minus_inf'])
@pytest.mark.xfail(strict=True, reason=(
    "archeus/core/routing/router.py:88-91 worst() keeps a negative window as a reading, "
    "so the account is selected as if it had free capacity; claude_sessions/usage.py:112-114 "
    "passes a negative provider percent through (only bool and non-finite are refused)"))
def test_a_negative_window_is_not_a_reading_of_free_capacity(pct):
    d = R.route(task(), snap([harness('h')], [acct('acc_a', 'h', usage=pct)]))
    assert d['result'] != 'selected'


def test_duplicate_and_unknown_preferences_leave_the_choice_and_its_reason_intact():
    s = snap([harness('h')], [acct('acc_a', 'h', priority=2), acct('acc_b', 'h', priority=1)])
    d = R.route(task(preferred={'accounts': ['acc_a', 'acc_a', 'ghost_acc']}), s)
    assert d['selected'] == 'acc_a'
    assert d['why'].endswith('it is your preferred choice')
    assert 'ghost_acc' not in {c['resource'] for c in d['candidates']}


def test_the_same_accounts_in_any_input_order_give_the_same_decision():
    accts = [acct('acc_c', 'h'), acct('acc_a', 'h'), acct('acc_b', 'h')]
    base = R.route(task(), snap([harness('h')], accts))
    assert base['selected'] == 'acc_a'
    for order in (accts[::-1], accts[1:] + accts[:1]):
        d = R.route(task(), snap([harness('h')], order))
        assert (d['selected'], d['why'], steps(d)) == (
            base['selected'], base['why'], steps(base))


def test_a_decision_and_its_explanation_carry_no_home_or_secret_of_an_account():
    home = 'HOME-' + 'MARKER'
    token = 'sk-' + 'ant-' + 'x' * 20
    a = acct('acc_a', 'h')
    a['home_ref'] = home
    a['policy']['note'] = token
    d = R.route(task(), snap([harness('h')], [a]))
    text = json.dumps(d) + R.explain(d, task())
    assert home not in text and token not in text and 'home_ref' not in text


def test_nothing_configured_is_blocked_with_no_promised_time():
    d = R.route(task(), snap([], []))
    assert (d['result'], d['selected'], d['candidates'], d['unblock_at']) == (
        'blocked', None, [], None)
