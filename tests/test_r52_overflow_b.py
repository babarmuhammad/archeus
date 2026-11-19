"""R52 overflow sweep, claude_sessions: an int past float range (10 ** 400) read from a
settings file, memory graph, workspace manifest, latch file, usage response or codex
rollout must be refused the way inf or nan is refused, not raise OverflowError.

math.isfinite(int) and float(int) both raise OverflowError on 10 ** 400, and an
isinstance(x, (int, float)) guard lets the int through. Each probe is a strict xfail
that fails with OverflowError under --runxfail.
"""

import pytest

from claude_sessions import codex, conventions, memhub, memory, quota, rotate, ui, usage, workspace

BIG = 10 ** 400


@pytest.mark.xfail(strict=True, raises=OverflowError, reason=(
    "claude_sessions/memory.py charge: prev cost_usd_total read from the graph file is an "
    "int past float range; math.isfinite raises"))
def test_charge_refuses_a_cost_total_past_float_range(monkeypatch):
    monkeypatch.setattr(memory, 'last_call_cost', 0.25)
    mem = {'cost_usd_total': BIG}
    assert memory.charge(mem) == 0.25
    assert mem['cost_usd_total'] == 0.25


@pytest.mark.xfail(strict=True, raises=OverflowError, reason=(
    "claude_sessions/conventions.py _confidence: an int confidence past float range passes "
    "the isinstance guard and math.isfinite raises"))
def test_confidence_past_float_range_reads_as_zero():
    assert conventions._confidence({'confidence': BIG}) == 0


@pytest.mark.xfail(strict=True, raises=OverflowError, reason=(
    "claude_sessions/memhub.py hub_screen: last_cost_usd past float range from the graph "
    "file reaches math.isfinite in the frame"))
def test_memory_frame_with_cost_past_float_range_renders(monkeypatch):
    mem = {'last_cost_usd': BIG, 'last_extracted': 1}
    monkeypatch.setattr(memhub, '_state', lambda p, f: {
        'mem': mem, 'est': 0, 'entities': [], 'lessons': [], 'pending': [], 'settings': {},
        'hook_on': False, 'rules_on': True, 'auto_on': False, 'enc': 'x'})

    class _Stop(Exception):
        pass

    def _wait(*a, **k):
        raise _Stop()
    monkeypatch.setattr(ui, 'wait_event', _wait)
    with pytest.raises(_Stop):
        memhub.hub_screen('p', 'f', 'name')


@pytest.mark.xfail(strict=True, raises=OverflowError, reason=(
    "claude_sessions/workspace.py _is_count: sessions_at_gen read from the manifest is an int "
    "past float range; math.isfinite raises"))
def test_is_count_refuses_an_int_past_float_range():
    assert workspace._is_count(BIG) is False


@pytest.mark.xfail(strict=True, raises=OverflowError, reason=(
    "claude_sessions/usage.py _extract_windows norm: float() of an int past float range "
    "from a usage response raises OverflowError, not caught"))
def test_usage_window_past_float_range_is_dropped():
    assert usage._extract_windows({'limits': [{'percent': BIG, 'group': 'session'}]}) == []


@pytest.mark.xfail(strict=True, raises=OverflowError, reason=(
    "claude_sessions/rotate.py threshold: float() of rotate_threshold past float range from "
    "settings.json raises OverflowError, not caught"))
def test_rotate_threshold_past_float_range_falls_back_to_default(monkeypatch):
    monkeypatch.setattr(rotate, '_settings', lambda: {'rotate_threshold': BIG})
    assert rotate.threshold() == rotate.THRESHOLD_DEFAULT


@pytest.mark.xfail(strict=True, raises=OverflowError, reason=(
    "claude_sessions/quota.py _latch_get: float() of an 'until' past float range from the "
    "latch file raises OverflowError, not caught"))
def test_latch_until_past_float_range_is_no_latch(monkeypatch):
    monkeypatch.setattr(quota, '_latch_read', lambda: {'acct': {'until': BIG}})
    assert quota._latch_get('acct') == (0.0, False)


@pytest.mark.xfail(strict=True, raises=OverflowError, reason=(
    "claude_sessions/codex.py _rl_window: float() of used_percent past float range from a "
    "codex rollout raises OverflowError, not caught"))
def test_codex_used_percent_past_float_range_is_no_window():
    assert codex._rl_window({'used_percent': BIG}) is None


@pytest.mark.xfail(strict=True, raises=OverflowError, reason=(
    "claude_sessions/ui.py _usd_cap: float() of headless_budget_usd past float range from "
    "settings.json raises OverflowError, not caught"))
def test_usd_cap_past_float_range_is_no_cap():
    assert ui._usd_cap(BIG) is None
