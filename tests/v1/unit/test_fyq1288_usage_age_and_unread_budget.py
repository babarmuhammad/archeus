"""fyq1288 (Q111, Q112): a stored usage reading older than its own window counts as
unknown, and an account with no readable window is fallback-only whatever its budget.

The clock is injected (`now=`), so nothing sleeps and nothing reads the wall clock.
"""

import pytest

from archeus.core.application import resources
from archeus.core.routing import router as R
from v1.unit.test_gaps_core_application_resources import (  # noqa: F401  (fixtures)
    HARNESS, NOW, account, actors, db, read, snapshot_row)

HOUR = 3600
DAY = 24 * HOUR


class _NoFeed:
    def read(self, info):
        return None


def _stored(db, actors, window, age_s, pct=40.0):
    acc = account(db, actors)
    snapshot_row(db, actors, acc, window=window, pct=pct, observed_at=NOW - age_s)
    return acc


def _entry(db, acc):
    """The account's snapshot entry as the builder makes it, with the live read failing."""
    out, _ = read(db, resources._registered, {HARNESS}, _NoFeed(), NOW)
    return next(e for e in out if e['id'] == acc)


def test_session_reading_six_hours_old_is_unknown(db, actors):
    acc = _stored(db, actors, '5h', 6 * HOUR)
    assert _entry(db, acc)['usage'] is None


def test_session_reading_one_hour_old_still_counts(db, actors):
    acc = _stored(db, actors, '5h', HOUR)
    assert _entry(db, acc)['usage']['windows'] == {'5h': 40.0}


def test_weekly_reading_eight_days_old_is_unknown(db, actors):
    acc = _stored(db, actors, '7d', 8 * DAY)
    assert _entry(db, acc)['usage'] is None


def test_weekly_reading_two_days_old_still_counts(db, actors):
    acc = _stored(db, actors, '7d', 2 * DAY)
    assert _entry(db, acc)['usage']['windows'] == {'7d': 40.0}


def test_expired_session_reading_makes_the_account_fallback_only(db, actors):
    acc = _stored(db, actors, '5h', 6 * HOUR)
    c = {'_a': _entry(db, acc)}
    why = R._allocation(c, {'subject': 'task', 'size': 'S'}, {})
    assert why == 'no readable usage window and no budget: used only as a fallback'
    assert c['fallbackable'] is True


def _alloc(*, budgets, running, measures=None):
    policy = {'allocation_pct': 100, 'reserve_pct': 0, 'brain_reserve_pct': 0,
              'budgets': budgets}
    ledger = {'tokens_today': 0, 'cost_today': 0.0, 'running': running,
              'complete': {'tokens': True, 'cost': True}}
    a = {'registered': True, 'policy': policy, 'usage': None, 'ledger': ledger,
         'usage_measures': measures}
    c = {'_a': a}
    why = R._allocation(c, {'subject': 'task', 'size': 'S'}, {})
    return why, c


def test_no_window_with_an_unreached_budget_is_fallback_only():
    why, c = _alloc(budgets={'concurrency': 1}, running=0)
    assert why == 'no readable usage window: used only as a fallback'
    assert c['fallbackable'] is True


def test_no_window_with_a_reached_budget_is_fallback_only_with_the_budget_reason():
    why, c = _alloc(budgets={'concurrency': 1}, running=1)
    assert why == 'budget reached: concurrency'
    assert c['fallbackable'] is True


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: Q112 (a) says fallback-only whatever the budget; '
    'tests/v1/unit/test_routing_units.py:271-273 pins a no-window tokens budget as selected '
    'and is not authorised on this card. Recommendation: authorise that pin and drop the '
    'concurrency-only condition in router._allocation.'))
def test_no_window_with_an_unreached_tokens_budget_is_fallback_only():
    _, c = _alloc(budgets={'tokens_per_day': 100}, running=0, measures=['tokens'])
    assert c.get('fallbackable') is True
