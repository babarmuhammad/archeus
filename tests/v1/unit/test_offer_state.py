"""ADR-0036 §3: an offer's state is the first rung that fails."""

import pytest

from archeus.core.routing.availability import offer_state

POLICY = {'allocation_pct': 80, 'reserve_pct': 0, 'brain_reserve_pct': 10, 'budgets': None}
TOOL = {'name': 'Tool', 'installed': True, 'served': True, 'breaker': None}


def account(**over):
    return dict({'health': 'AVAILABLE', 'limited_until': None, 'policy': POLICY, 'usage': None,
                 'ledger': {'tokens_today': 0, 'cost_today': 0, 'running': 0}}, **over)


def test_usage_that_stops_missions_but_not_own_calls_is_available_and_says_so():
    # own calls stop at 80 % (allocation - reserve), missions at 70 % (less the own-call reserve)
    for used, said in ((70, True), (79, True), (69, False)):
        got = offer_state(account(usage={'windows': {'5h': used}}), TOOL)
        assert got['state'] == 'AVAILABLE'
        assert got['reason'] == (None if not said else 'Its usage is at %d%%: only Archeus\'s own '
                                 'small calls still run here, missions wait.' % used)


@pytest.mark.parametrize('acc,tool,state', [
    (account(), {}, 'AVAILABLE'),
    (account(health='CONSTRAINED'), {}, 'AVAILABLE'),
    (account(policy=None, health='DISABLED'), {'installed': False}, 'NOT_CONFIGURED'),
    (account(health='DISABLED'), {'installed': False}, 'DISABLED'),
    (account(health='UNAUTHENTICATED'), {'installed': False}, 'HARNESS_UNSUPPORTED'),
    (account(), {'served': False}, 'HARNESS_UNSUPPORTED'),
    (account(health='UNVERIFIED'), {}, 'AUTH_REQUIRED'),
    (account(health='UNAUTHENTICATED'), {'breaker': {'state': 'open', 'until': 'T'}},
     'AUTH_REQUIRED'),
    (account(health='DEGRADED'), {}, 'HEALTH_CHECK_FAILED'),
    (account(health='OPEN'), {}, 'HEALTH_CHECK_FAILED'),
    (account(), {'breaker': {'state': 'open', 'until': 'T'}}, 'HEALTH_CHECK_FAILED'),
    (account(), {'breaker': {'state': 'half_open', 'until': 'T'}}, 'AVAILABLE'),
    (account(health='LIMITED', limited_until='T'), {}, 'UNAVAILABLE'),
    (account(usage={'windows': {'5h': 69}}), {}, 'AVAILABLE'),
    (account(usage={'windows': {'5h': 80}}), {}, 'UNAVAILABLE'),
    (account(policy=dict(POLICY, budgets={'tokens_per_day': 5}),
             ledger={'tokens_today': 5, 'cost_today': 0, 'running': 0}), {}, 'UNAVAILABLE'),
])
def test_the_first_failing_rung(acc, tool, state):
    got = offer_state(acc, dict(TOOL, **tool))
    assert got['state'] == state
    assert bool(got['reason']) is (state != 'AVAILABLE')
    if acc['limited_until']:
        assert got['until'] == 'T'
