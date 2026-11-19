"""R52 probes: an int past float range (10 ** 400) reaching math.isfinite raises OverflowError
where the site should refuse the value like inf or nan. Each probe is a strict xfail that
fails with OverflowError until its guard lands.
"""

import pytest

from archeus.core.application import executions
from archeus.core.domain import entities, ids
from archeus.core.execution import pressure as P

HUGE = 10 ** 400
_WHY = 'math.isfinite(10 ** 400) raises OverflowError instead of refusing the value'


@pytest.mark.xfail(strict=True, raises=OverflowError, reason=_WHY + ' (executions._usage)')
def test_a_huge_cost_from_a_harness_is_dropped_not_a_crash():
    assert executions._usage({'total_cost_usd': HUGE, 'input_tokens': 3}) == {'tokens_in': 3}


@pytest.mark.xfail(strict=True, raises=OverflowError, reason=_WHY + ' (Mission resource_preferences)')
def test_a_mission_spend_cap_past_float_range_is_refused():
    with pytest.raises(ValueError):
        entities.Mission(id=ids.new_id('mission'), workspace_id=ids.GLOBAL_WORKSPACE, title='T',
                         objective='O', resource_preferences={'max_cost_usd': HUGE})


@pytest.mark.xfail(strict=True, raises=OverflowError, reason=_WHY + ' (Execution.pressure)')
def test_an_execution_pressure_past_float_range_is_refused():
    with pytest.raises(ValueError):
        entities.Execution(id=ids.new_id('execution'), task_id=ids.new_id('task'),
                           mission_id=ids.new_id('mission'), plan_id=ids.new_id('plan'),
                           attempt=1, pressure=HUGE)


@pytest.mark.xfail(strict=True, raises=OverflowError, reason=_WHY + ' (ResourcePolicy budgets)')
def test_a_budget_past_float_range_is_refused():
    with pytest.raises(ValueError):
        entities.ResourcePolicy(id=ids.new_id('resource_policy'), account_id=ids.new_id('account'),
                                budgets={'cost_per_day': HUGE})


@pytest.mark.xfail(strict=True, raises=OverflowError, reason=_WHY + ' (UsageSnapshot utilisation_pct)')
def test_a_utilisation_past_float_range_is_refused():
    with pytest.raises(ValueError, match='utilisation_pct'):
        entities.UsageSnapshot(id=ids.new_id('usage_snapshot'), account_id=ids.new_id('account'),
                               window='5h', utilisation_pct=HUGE, source='usage_api',
                               observed_at='2026-11-15T00:00:00Z')


@pytest.mark.xfail(strict=True, raises=OverflowError, reason=_WHY + ' (UsageLedger cost_usd)')
def test_a_ledger_cost_past_float_range_is_refused():
    with pytest.raises(ValueError, match='cost_usd'):
        entities.UsageLedger(id=ids.new_id('usage_ledger'), route_decision_id=ids.new_id('route_decision'),
                             cost_usd=HUGE)


@pytest.mark.xfail(strict=True, raises=OverflowError, reason=_WHY + ' (pressure.reported window)')
def test_a_window_past_float_range_leaves_pressure_unmeasured():
    _ctx, got = P.reported({'input_tokens': 10}, HUGE, 'declared', 1, None)
    assert got is None
