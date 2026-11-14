"""T-1782: claude_sessions/quota.py limit windows (session and weekly) and the clock.

Scope set by the coordinator (no card file). quota.py has no daily window: the
account-wide windows are 'session' (5h) and 'weekly' (ACCOUNT_WINDOWS, quota.py:
ACCOUNT_WINDOWS line). Probes, with the source line each one pins:

1  test_weekly_window_blocks_when_it_is_the_fuller_one      quota.py:260-293 worst_window, :296-307 reason
2  test_negative_percent_from_a_malformed_poll_never_blocks usage.py:322-327 norm clamps, quota.py:260-293
3  test_unreadable_percent_is_skipped_and_a_sibling_counts  usage.py:322-327 norm returns None, quota.py:260-293
4  test_reset_on_a_later_day_names_the_weekday              quota.py:296-307 reason, usage.py:267-276 _fmt_reset
5  test_a_refusal_is_trusted_for_exactly_its_ttl            quota.py:44 _OBSERVED_TTL, :299 strict '>', :190-214 note_limit
6  test_the_offer_cooldown_is_exactly_ten_minutes           quota.py:165 OFFER_COOLDOWN, :174-177 offered_recently
7  test_a_latch_survives_the_clock_stepping_back            quota.py:129-133 _latch_read (cache test, no lower bound)
8  test_a_latch_cannot_outlive_the_observation_ttl          quota.py:143-149 _latch_get (until taken as written)
9  test_a_stale_poll_passes_through                         quota.py:15 docstring promise, :280 worst_window (no fetched_at check)

Clock is quota.time replaced by a fake; account state is usage._acct_state
replaced by a dict; the latch file lives under tmp_path via _c.settings_file.
No config dir, home, credentials, subprocess or network.
"""

import json
import os
import re
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from claude_sessions import config as _c
from claude_sessions import quota, usage

T0 = 1_800_000_000.0


@pytest.fixture
def clock(monkeypatch, tmp_path):
    now = [T0]
    monkeypatch.setattr(quota, 'time', SimpleNamespace(time=lambda: now[0]))
    monkeypatch.setattr(_c, 'settings_file', str(tmp_path / 'archeus.json'))
    monkeypatch.setattr(usage, '_acct_state', {})
    quota.reset()
    yield now
    quota.reset()


def _cfg(tmp_path):
    return str(tmp_path / 'acct')


def _w(kind, pct):
    return {'kind': kind, 'percent': pct}


def _poll(cfg, windows, fetched_at=T0):
    usage._acct_state[cfg] = {'name': 'acct', 'status': 'ok',
                              'data': {'limits': windows}, 'fetched_at': fetched_at}


def _write_latch(cfg, until):
    with open(quota.latch_file(), 'w', encoding='utf-8') as f:
        json.dump({quota._key(cfg): {'until': until, 'window': True}}, f)


def test_weekly_window_blocks_when_it_is_the_fuller_one(clock, tmp_path):
    cfg = _cfg(tmp_path)
    _poll(cfg, [_w('session', 40), _w('weekly', 100)])
    assert quota.reason(cfg) == 'weekly limit full'
    _poll(cfg, [_w('session', 100), _w('weekly', 60)])
    assert quota.reason(cfg) == 'session limit full'
    _poll(cfg, [_w('session', 40), _w('weekly', 99.9)])
    assert quota.reason(cfg) == ''


def test_negative_percent_from_a_malformed_poll_never_blocks(clock, tmp_path):
    cfg = _cfg(tmp_path)
    _poll(cfg, [_w('weekly', -500), _w('session', '-5')])
    assert quota.worst_window(cfg)[0] == 0.0
    assert quota.reason(cfg) == ''


def test_unreadable_percent_is_skipped_and_a_sibling_counts(clock, tmp_path):
    cfg = _cfg(tmp_path)
    _poll(cfg, [_w('session', 'n/a'), _w('weekly', 100)])
    assert quota.worst_window(cfg) == (100.0, 'weekly', '')
    assert quota.reason(cfg) == 'weekly limit full'
    _poll(cfg, [_w('session', 'n/a'), _w('weekly', None), _w('weekly', 'nan')])
    assert quota.reason(cfg) == ''


def test_reset_on_a_later_day_names_the_weekday(clock, tmp_path):
    cfg = _cfg(tmp_path)
    stamp = (datetime.now(timezone.utc) + timedelta(days=2)).strftime(
        '%Y-%m-%dT%H:%M:%SZ')
    usage._acct_state[cfg] = {'name': 'acct', 'status': 'ok', 'fetched_at': T0,
                              'data': {'limits': [
                                  {'kind': 'weekly', 'percent': 100,
                                   'resets_at': stamp}]}}
    assert re.fullmatch(r'weekly limit full \(resets [A-Z][a-z]{2} \d{2}:\d{2}\)',
                        quota.reason(cfg))


def test_a_refusal_is_trusted_for_exactly_its_ttl(clock, tmp_path):
    cfg = _cfg(tmp_path)
    quota.note_limit(cfg)
    clock[0] = T0 + quota._OBSERVED_TTL - 1
    assert quota.reason(cfg) == 'account rate-limited by Claude'
    clock[0] = T0 + quota._OBSERVED_TTL
    assert quota.reason(cfg) == ''


def test_the_offer_cooldown_is_exactly_ten_minutes(clock, tmp_path, monkeypatch):
    stamp = tmp_path / 'stamp'
    stamp.write_text('', encoding='utf-8')
    os.utime(stamp, (T0, T0))
    monkeypatch.setattr(quota, '_offer_stamp', lambda sid: str(stamp))
    clock[0] = T0 + quota.OFFER_COOLDOWN - 1
    assert quota.offered_recently('s')
    clock[0] = T0 + quota.OFFER_COOLDOWN
    assert not quota.offered_recently('s')


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason='defect: claude_sessions/quota.py:132 _latch_read tests '
           '"now - _latch[0] < _LATCH_TTL" with no lower bound, so after the '
           'clock steps back the cache from before the step is served until '
           'the clock passes it; offered_recently at quota.py:177 already has '
           'the 0 <= guard')
def test_a_latch_survives_the_clock_stepping_back(clock, tmp_path):
    cfg = _cfg(tmp_path)
    clock[0] = 10_000.0
    assert quota.reason(cfg) == ''
    _write_latch(cfg, until=10_500.0)
    clock[0] = 9_000.0
    assert quota.reason(cfg) == 'account rate-limited by Claude'


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason='defect: claude_sessions/quota.py:149 _latch_get takes "until" as '
           'written, so a latch from a writer whose clock runs ahead blocks '
           'past _OBSERVED_TTL (quota.py:44), which the constant says is how '
           'long a seen limit error is trusted')
def test_a_latch_cannot_outlive_the_observation_ttl(clock, tmp_path):
    cfg = _cfg(tmp_path)
    _write_latch(cfg, until=T0 + 10 * 86400)
    clock[0] = T0 + quota._OBSERVED_TTL + 1
    assert quota.reason(cfg) == ''


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason='defect: claude_sessions/quota.py:280 worst_window checks status '
           'and data but never fetched_at, so an ok poll three days old at 100% '
           'still blocks; the module docstring (quota.py:15) says a stale poll '
           'passes through')
def test_a_stale_poll_passes_through(clock, tmp_path):
    cfg = _cfg(tmp_path)
    _poll(cfg, [_w('weekly', 100)], fetched_at=T0 - 3 * 86400)
    assert quota.reason(cfg) == ''
