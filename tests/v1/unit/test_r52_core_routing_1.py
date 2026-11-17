"""archeus/core/routing/router.py `worst` and archeus/core/routing/usage.py: the fullest window
a route reads from a usage reading, and the feeds that produce those readings. The legacy
poller is replaced by a fake windows_snapshot; no network, no file, no process."""

import pytest

from archeus.core.routing import router as R
from archeus.core.routing import usage


@pytest.mark.xfail(strict=True, reason='router.py:89 worst: a window whose reading is None makes '
                                       '`v >= 0` raise TypeError inside the routing transaction, '
                                       'instead of reading as unknown')
def test_a_window_with_no_reading_is_unknown_and_does_not_raise():
    assert R.worst({'windows': {'5h': None}}) is None


@pytest.mark.xfail(strict=True, reason='router.py:89 worst: a window whose reading is text makes '
                                       '`v >= 0` raise TypeError, instead of reading as unknown')
def test_a_window_whose_reading_is_text_is_unknown_and_does_not_raise():
    assert R.worst({'windows': {'5h': 'high'}}) is None


def test_the_fullest_known_window_is_the_reading_a_route_sees():
    assert R.worst({'windows': {'5h': 40.0, '7d': 10.0}}) == 40.0


def test_a_negative_window_is_never_free_capacity():
    assert R.worst({'windows': {'5h': -5.0}}) is None


def test_a_fake_feed_with_no_default_reads_unknown_for_every_account():
    assert usage.FakeUsageFeed(default_pct=None).read({'id': 'acc_a'}) is None


def test_a_fake_feed_reports_a_set_window_with_its_reset_and_its_source():
    feed = usage.FakeUsageFeed(default_pct=0.0, clock=lambda: 100.0)
    feed.set('acc_a', '7d', 55, resets_at='2026-11-20T00:00:00Z')
    got = feed.read({'id': 'acc_a'})
    assert got == {'windows': {'7d': 55.0}, 'resets_at': {'7d': '2026-11-20T00:00:00Z'},
                   'observed_at': 100.0, 'source': 'scripted'}


def test_a_legacy_feed_maps_the_session_and_weekly_labels_to_its_windows(monkeypatch):
    from claude_sessions import usage as legacy
    monkeypatch.setattr(legacy, 'windows_snapshot',
                        lambda home, poll: ([('session', 30.0, 'r1'), ('weekly', 60.0, None),
                                             ('opus', 90.0, None)], 100.0, 'ok'))
    got = usage.LegacyUsageFeed().read({'id': 'acc_a', 'harness_id': 'claude_code',
                                        'home_ref': '/home/x'})
    assert got == {'windows': {'5h': 30.0, '7d': 60.0}, 'resets_at': {'5h': 'r1'},
                   'observed_at': 100.0, 'source': 'usage_api'}


@pytest.mark.xfail(strict=True, reason='usage.py:63-70 LegacyUsageFeed.read: a session window '
                                       'whose percentage is None is kept as a window of None; '
                                       'only a reading that was observed may be returned')
def test_a_legacy_window_without_a_percentage_is_not_a_reading(monkeypatch):
    from claude_sessions import usage as legacy
    monkeypatch.setattr(legacy, 'windows_snapshot',
                        lambda home, poll: ([('session', None, None)], 100.0, 'ok'))
    assert usage.LegacyUsageFeed().read({'id': 'acc_a', 'harness_id': 'claude_code',
                                         'home_ref': '/home/x'}) is None


def test_a_non_claude_account_has_no_legacy_reading_and_no_poll(monkeypatch):
    from claude_sessions import usage as legacy
    monkeypatch.setattr(legacy, 'windows_snapshot',
                        lambda *a, **k: pytest.fail('polled for a non-claude account'))
    assert usage.LegacyUsageFeed().read({'id': 'acc_b', 'harness_id': 'pi',
                                         'home_ref': '/home/x'}) is None
