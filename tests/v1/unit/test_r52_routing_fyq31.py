"""R52 probes for the routing readers of a usage percentage: router.worst (the fullest
window) and the legacy usage feed (usage.py, read). A JSON boolean is not a reading
(bool is an int in Python), and NaN says nothing about how full a window is.

Infinity is deliberately not probed here: test_gaps27_core_routing_b pins an infinite
window as exhausted, and that stays.
"""

import pytest

from archeus.core.routing import router as R
from archeus.core.routing import usage as U


@pytest.mark.parametrize('value', [True, False])
def test_a_boolean_window_reading_is_unknown(value):
    assert R.worst({'windows': {'5h': value}}) is None


@pytest.mark.parametrize('value', [True, float('nan')])
def test_the_legacy_feed_refuses_a_boolean_or_nan_percentage(monkeypatch, value):
    from claude_sessions import usage as cs_usage
    monkeypatch.setattr(cs_usage, 'windows_snapshot',
                        lambda home, poll=False: ([('session', value, None)], 1.0, 'ok'))
    feed = U.LegacyUsageFeed()
    got = feed.read({'harness_id': 'claude_code', 'home_ref': '/x'})
    assert got is None or '5h' not in got.get('windows', {})
