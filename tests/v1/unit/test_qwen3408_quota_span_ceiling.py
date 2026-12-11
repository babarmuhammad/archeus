"""T-3408: the observed-limit span must not outrun the longest plan window.

`note_limit` extends its span to `_window_reset_ts(cfgdir) - now`, and
`_window_reset_ts` returns whatever reset instant the poller's cache holds.
A corrupt or far-future cached reset therefore made the span unbounded (a
ten-year reset made the account "spent" for ten years). The fix clamps the
reset span at `_MAX_WINDOW_SPAN` (7 days, the longest plan window) while
keeping the 900 s `_OBSERVED_TTL` default when the reset is unknown.

Everything lives under tmp_path: the latch file is redirected via
`_c.settings_file`, and only `monkeypatch` and `tmp_path` touch state.
"""

import time

import pytest

from claude_sessions import config as _c
from claude_sessions import events, quota, usage

#: one decade out: today the stored span would be about ten years
FAR_FUTURE_SECONDS = 10 * 365 * 86400


@pytest.fixture(autouse=True)
def _sandbox(monkeypatch, tmp_path):
    quota.reset()
    monkeypatch.setattr(_c, 'settings_file', str(tmp_path / 'archeus.json'))
    monkeypatch.setattr(events, 'path', lambda: str(tmp_path / 'events.jsonl'))
    events._recent.clear()
    monkeypatch.setattr(usage, '_acct_state', {}, raising=False)
    yield
    quota.reset()


def _note(monkeypatch, tmp_path, reset_at):
    """note_limit with the cached reset pinned; returns the stored span over now."""
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path))
    monkeypatch.setattr(quota, '_window_reset_ts', lambda cfgdir=None: reset_at)
    now = time.time()
    quota.note_limit(cfgdir=str(tmp_path))
    return quota._observed[quota._key(str(tmp_path))] - now


def test_a_far_future_reset_is_capped_at_the_longest_plan_window(monkeypatch, tmp_path):
    """The trigger: a cached reset ten years out used to store a ten-year span.

    Removing the min() clamp in note_limit makes this fail (span ~10 years).
    """
    span = _note(monkeypatch, tmp_path, time.time() + FAR_FUTURE_SECONDS)
    assert span <= 7 * 24 * 3600 + 5


def test_unknown_reset_keeps_the_900_second_default(monkeypatch, tmp_path):
    """Reset unknown (0.0) must stay the plain _OBSERVED_TTL, not 0 or a cap artefact."""
    monkeypatch.setattr(quota, '_MAX_WINDOW_SPAN', 1.0)  # the cap must not shrink this
    span = _note(monkeypatch, tmp_path, 0.0)
    assert quota._OBSERVED_TTL - 5 <= span <= quota._OBSERVED_TTL + 5


def test_a_reset_inside_the_cap_is_honoured_unchanged(monkeypatch, tmp_path):
    """The clamp must not shorten a legitimate window span (a 5-hour session)."""
    span = _note(monkeypatch, tmp_path, time.time() + 5 * 3600)
    assert 5 * 3600 - 5 <= span <= 5 * 3600 + 5


def test_the_cap_constant_is_one_week():
    assert quota._MAX_WINDOW_SPAN == 7 * 24 * 3600
