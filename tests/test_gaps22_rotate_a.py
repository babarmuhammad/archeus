"""T-1706 · gap probes for claude_sessions/rotate.py: a hand-edited disabled list,
the switch threshold at its exact edge, an empty roster, a folder that is not on
the roster, a cool-down stamp dated after now, and a NaN threshold. Accounts,
usage cache, settings, events and the offer stamp are all faked; nothing runs.
"""

import json
import os
import time

import pytest

from claude_sessions import config as _c
from claude_sessions import events, quota, rotate, usage


def _data(pct):
    return {'limits': [{'kind': 'session', 'percent': pct,
                        'resets_at': '2026-09-01T15:00:00Z'}]}


def _account(tmp_path, name, pct):
    d = tmp_path / name
    d.mkdir(exist_ok=True)
    (d / '.credentials.json').write_text(json.dumps(
        {'claudeAiOauth': {'accessToken': 'tok-' + name,
                           'expiresAt': 9999999999000}}), encoding='utf-8')
    usage._acct_state[str(d)] = {'name': name, 'status': 'ok', 'data': _data(pct)}
    return str(d)


@pytest.fixture(autouse=True)
def _clean(monkeypatch, tmp_path):
    quota.reset()
    monkeypatch.setattr(events, 'path', lambda: str(tmp_path / 'events.jsonl'))
    events._recent.clear()
    monkeypatch.setattr(usage, '_acct_state', {}, raising=False)
    monkeypatch.setattr(quota, '_interactive', lambda: False)
    monkeypatch.setattr(quota, '_offer_stamp',
                        lambda sid: str(tmp_path / ('s-%s.stamp' % (sid or 'x'))))


def _settings(monkeypatch, accounts=(), **over):
    s = {'headless_quota': 'prompt', 'rotate_mode': 'ask'}
    s.update(over)
    monkeypatch.setattr(_c, 'load_settings', lambda: dict(s))
    monkeypatch.setattr(_c, 'all_config_dirs',
                        lambda: [(os.path.basename(d), d) for d in accounts])


def test_a_hand_edited_disabled_list_keeps_only_real_entries(monkeypatch, tmp_path):
    real = str(tmp_path / 'kept')
    _settings(monkeypatch, rotate_disabled='kept')
    assert rotate.disabled() == set()
    _settings(monkeypatch, rotate_disabled=['', '   ', 5, None, real])
    assert rotate.disabled() == {rotate._norm(_c.resolve_config_dir(real))}


def test_an_account_exactly_at_the_threshold_is_spent_and_one_tenth_below_is_not(
        monkeypatch, tmp_path):
    at = _account(tmp_path, 'at', 98.0)
    below = _account(tmp_path, 'below', 97.9)
    _settings(monkeypatch, [at, below])
    assert rotate.threshold() == 98.0
    assert rotate.spent(at) is True
    assert rotate.spent(below) is False
    assert rotate.elect(at) == _c.resolve_config_dir(below)


def test_with_no_accounts_at_all_the_state_names_the_live_one_and_claims_no_switch(
        monkeypatch):
    _settings(monkeypatch)
    st = rotate.state()
    assert st['accounts'] == [] and st['rotating'] is False
    assert st['next'] == st['live'] and st['next_name'] == st['live_name']
    assert rotate.elect(st['live']) == st['live']


def test_a_folder_off_the_roster_is_named_by_its_own_name(monkeypatch, tmp_path):
    _settings(monkeypatch, [])
    assert rotate.name_of(str(tmp_path / 'acct-two')) == 'acct-two'


@pytest.mark.xfail(strict=True, reason=(
    "quota.py:177 a stamp dated after now gives a negative age, which is below "
    "OFFER_COOLDOWN, so rotate.py:233 reports it as offered recently for the whole "
    "clock skew plus 600 s"))
def test_a_cooldown_stamp_from_after_now_does_not_suppress_offers(monkeypatch, tmp_path):
    quota.mark_offered('S9')
    stamp = quota._offer_stamp('S9')
    later = time.time() + 3600
    os.utime(stamp, (later, later))
    assert rotate.recently_offered('S9') is False


@pytest.mark.xfail(strict=True, reason=(
    "rotate.py:103 float('nan') parses and rotate.py:106 min(100.0, nan) returns "
    "100.0, so a NaN threshold becomes one no account reaches; test_rotate.py:89 "
    "already treats 'nonsense' as the default"))
def test_a_nan_threshold_is_the_default_like_any_other_non_number(monkeypatch):
    _settings(monkeypatch, rotate_threshold='nan')
    assert rotate.threshold() == rotate.THRESHOLD_DEFAULT
