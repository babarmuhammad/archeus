"""T-1613: the usage ceiling and the budgets of one candidate (router.py
`_allocation`, `_budgets`: the boundaries, the fallback flags and the order in
which a reached budget beats an unknown one) and the candidate order
(`order_key`: each rung decides before the ones after it). Pure functions over
dict snapshots; the module constants are patched through monkeypatch only.
"""

import pytest

from archeus.core.domain import entities, ids
from archeus.core.routing import router as R

MODELS = [{'id': 'm_small', 'tier': 'small'}, {'id': 'm_large', 'tier': 'large'}]
POLICY = {'allocation_pct': 100, 'reserve_pct': 0, 'brain_reserve_pct': 0, 'budgets': {}}
REQ = {'subject': 'task', 'size': 'M'}


def _ledger(tokens=0, cost=0.0, running=0, complete=None):
    done = {'tokens': True, 'cost': True} if complete is None else complete
    return {'tokens_today': tokens, 'cost_today': cost, 'running': running, 'complete': done}


def _alloc(*, window=10.0, budgets=None, ledger=None, measures=None, age_s=0, req=REQ,
           allocation=100):
    usage = None if window is None else {'windows': {'5h': window}, 'age_s': age_s}
    policy = dict(POLICY, allocation_pct=allocation, budgets=budgets or {})
    a = {'registered': True, 'policy': policy, 'usage': usage,
         'ledger': ledger or _ledger(), 'usage_measures': measures}
    c = {'_a': a}
    return R._allocation(c, req, {}), c


def test_projected_load_equal_to_the_ceiling_is_refused_one_under_passes(monkeypatch):
    monkeypatch.setitem(R.PROJECTED, 'M', 3)
    why, c = _alloc(window=97.0)
    assert c['fallbackable'] is True and c['usage'] == 97.0
    assert why == 'usage at 97% (+3 projected) is not under its 100% ceiling for tasks'
    why, c = _alloc(window=96.0)
    assert why is None and 'fallbackable' not in c


@pytest.mark.parametrize('window,constrained', [(95.0, True), (94.9, False)])
def test_constrained_is_inclusive_at_ceiling_minus_near(window, constrained):
    why, c = _alloc(window=window, req={'subject': 'task'})
    assert why is None
    assert c['constrained'] is constrained


def test_no_window_with_a_budget_is_evaluated_on_the_budget_alone():
    why, c = _alloc(window=None, budgets={'concurrency': 1}, ledger=_ledger(running=1))
    assert why == 'budget reached: concurrency'
    assert c['fallbackable'] is True and 'usage' not in c
    why, c = _alloc(window=None, budgets={'concurrency': 1}, ledger=_ledger(running=0))
    assert why == 'no readable usage window: used only as a fallback'
    assert c['fallbackable'] is True


def test_a_reached_budget_is_fallbackable_even_under_the_window_ceiling():
    why, c = _alloc(window=10.0, budgets={'tokens_per_day': 100},
                    ledger=_ledger(tokens=100), measures=['tokens'])
    assert why == 'budget reached: tokens_per_day'
    assert c['fallbackable'] is True and c['usage'] == 10.0


@pytest.mark.parametrize('budgets,ledger,measures', [
    ({'tokens_per_day': 100}, _ledger(tokens=10, complete={'tokens': False, 'cost': True}),
     ['tokens', 'cost']),
    ({'cost_per_day': 5}, _ledger(cost=1.0), ['tokens']),
], ids=['incomplete-ledger', 'measure-not-declared'])
def test_budget_unknown_when_its_measure_is_incomplete_or_undeclared(budgets, ledger,
                                                                    measures):
    why, _c = _alloc(budgets=budgets, ledger=ledger, measures=measures)
    key = next(iter(budgets))
    assert why == 'budget %s cannot be evaluated: usage partly unreported' % key


def test_concurrency_budget_is_never_unknown():
    why, _c = _alloc(budgets={'concurrency': 5}, ledger=_ledger(running=0,
                     complete={'tokens': False, 'cost': False}), measures=[])
    assert why is None


def test_a_reached_budget_wins_over_an_unknown_one():
    why, _c = _alloc(budgets={'tokens_per_day': 100, 'cost_per_day': 5},
                     ledger=_ledger(tokens=100, cost=0.0,
                                    complete={'tokens': True, 'cost': False}),
                     measures=['tokens', 'cost'])
    assert why == 'budget reached: tokens_per_day'


def test_an_entity_refuses_a_budget_key_the_router_cannot_evaluate():
    with pytest.raises(ValueError, match='a budget is one of'):
        entities.ResourcePolicy(id=ids.new_id('resource_policy'),
                                account_id=ids.new_id('account'),
                                budgets={'requests_per_day': 1})


def _cand(acc, *, priority=1, tier='small', constrained=False, resource='r'):
    return {'harness': 'h', 'account': acc, 'account_ref': None, 'priority': priority,
            'model': 'm_' + tier, 'constrained': constrained, 'resource': resource,
            '_a': {}, '_h': {'models': MODELS}}


ORDER_REQ = {'subject': 'task', 'preferred': {'accounts': ['pa']}}
ORDER_SNAP = {'affinity': {'harness': 'h', 'account': 'aff'}}


def test_order_key_is_the_tuple_the_rungs_name():
    c = _cand('aff', priority=3, tier='large', constrained=True, resource='z')
    assert R.order_key(c, ORDER_REQ, ORDER_SNAP) == (0, 1, 3, 2, 1, 'z')
    c = _cand('x', resource='q')
    assert R.order_key(c, ORDER_REQ, {}) == (1, 1, 1, 0, 0, 'q')


@pytest.mark.parametrize('winner,loser', [
    (dict(acc='aff', priority=9, tier='large', constrained=True, resource='z'),
     dict(acc='pa', priority=1, tier='small', resource='a')),
    (dict(acc='pa', priority=9, tier='large', constrained=True, resource='z'),
     dict(acc='l', priority=1, tier='small', resource='a')),
    (dict(acc='w', priority=1, tier='large', constrained=True, resource='z'),
     dict(acc='l', priority=9, tier='small', resource='a')),
    (dict(acc='w', priority=1, tier='small', constrained=True, resource='z'),
     dict(acc='l', priority=1, tier='large', resource='a')),
    (dict(acc='w', resource='z'), dict(acc='l', constrained=True, resource='a')),
    (dict(acc='w', resource='a'), dict(acc='l', resource='z')),
], ids=['affinity', 'preferred', 'priority', 'tier', 'constrained', 'resource'])
def test_each_rung_decides_before_the_ones_after_it(winner, loser):
    cands = [_cand(**loser), _cand(**winner)]
    ordered = sorted(cands, key=lambda c: R.order_key(c, ORDER_REQ, ORDER_SNAP))
    assert ordered[0] is cands[1]
