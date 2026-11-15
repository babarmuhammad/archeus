"""Gap probes, round 2, for claude_sessions stats.py, usage.py, rotate.py, versions.py,
sessions.py (_tok) and statusline.py (T-2026). quota.py and limit_hook.py are not probed here.

Round 1 (test_gaps27_cs_stats_a, _usage_a, _quota_a, _rotate_a, test_gaps27_rotate_a,
_versions_a, _statusline_a, _small_hooks_a) already pins: string and partial user
rates, negative counts, bad and offset timestamps, future mtimes, NaN and bool
thresholds, NaN and bool window percentages, spend exponent and list escapes, the
pre-release release-part rule, and the control characters of the statusline's
model, branch and style fields. Nothing here repeats those.

Strict xfails (each read end to end in source, and each fails on the asserted line):
- sessions.py:201       _tok passes float('inf') through, so one JSON Infinity token count
                        makes the session total infinite.
- stats.py:73           _cost_table takes NaN and inf rates from the settings file.
- stats.py:175          estimate_cost multiplies a 400-digit int by a float: OverflowError.
- stats.py:345, 541     a huge `days` makes timedelta(days=...) overflow: OverflowError.
- usage.py:112          a NaN or non-numeric spend percent is returned as the spend pct.
- versions.py:116       _ver_key drops the pre-release name, so alpha, beta and rc tie.
- statusline.py:160     the account name is printed without render.clean.
- statusline.py:350     the continue-on account name is printed without render.clean.

Seams: config.all_config_dirs, config.config_dir, stats.load_settings, rotate._settings,
rotate.enabled, rotate.hands_off, rotate.next_account and harnesses.instances are faked.
Everything else runs for real under tmp_path. No subprocess, no socket, no real account home.
"""

import math

import pytest

from claude_sessions import config as _c
from claude_sessions import harnesses, rotate, sessions, stats, usage, versions
from claude_sessions import statusline as sl

_PWN = '\x1b]0;pwned\x07'


@pytest.fixture(autouse=True)
def _no_settings(monkeypatch):
    monkeypatch.setattr(stats, 'load_settings', lambda: {})
    monkeypatch.setattr(rotate, '_settings', lambda: {})
    monkeypatch.setattr(_c, 'all_config_dirs', lambda: [])
    monkeypatch.setattr(harnesses, 'instances', lambda: [])


def _accounts(monkeypatch, tmp_path, names):
    dirs = []
    for i, name in enumerate(names):
        d = tmp_path / ('acct%d' % i)
        d.mkdir()
        dirs.append((name, str(d)))
    monkeypatch.setattr(_c, 'all_config_dirs', lambda: list(dirs))
    monkeypatch.setattr(_c, 'config_dir', dirs[0][1])
    return dirs


# ── pinned: correct behaviour that passes ───────────────────────────────────

def test_nan_token_count_reads_as_zero():
    assert sessions._tok(float('nan')) == 0


def test_negative_and_non_numeric_token_counts_read_as_zero():
    assert sessions._tok(-5) == 0
    assert sessions._tok('12') == 0
    assert sessions._tok(None) == 0


def test_a_400_digit_token_count_is_kept_exact():
    big = 10 ** 400
    assert sessions._tok(big) == big


def test_infinite_window_percent_is_clamped_into_0_to_100():
    data = {'limits': [{'kind': 'session', 'percent': float('inf')},
                       {'kind': 'weekly', 'percent': float('-inf')}]}
    got = dict((lbl, pct) for lbl, pct, _r in usage._extract_windows(data))
    assert got == {'session': 100.0, 'weekly': 0.0}


def test_spend_block_that_is_disabled_or_absent_is_none():
    assert usage._spend_of({'spend': {'enabled': False}}) is None
    assert usage._spend_of({}) is None


def test_spend_amount_is_minor_units_over_one_hundred():
    got = usage._spend_of({'spend': {'enabled': True, 'used': {'amount_minor': 1234}}})
    assert got['used'] == 12.34 and got['currency'] == 'USD'


def test_day_window_of_one_is_today_only_and_zero_is_empty():
    assert stats.usage_by_day([], days=1, silent=True) == []
    assert stats.usage_by_day([], days=0, silent=True) == []


def test_continue_row_names_a_plain_successor_account(monkeypatch, tmp_path):
    dirs = _accounts(monkeypatch, tmp_path, ['home', 'work'])
    monkeypatch.setattr(rotate, 'enabled', lambda: True)
    monkeypatch.setattr(rotate, 'hands_off', lambda: False)
    monkeypatch.setattr(rotate, 'next_account', lambda exclude=None: dirs[1][1])
    out = sl._rotate_bit({'rate_limits': {'five_hour': {'used_percentage': 99}},
                          'session_id': 'sid'})
    assert 'work' in out and 'continue on' in out


def test_account_bit_names_a_plain_account(monkeypatch, tmp_path):
    _accounts(monkeypatch, tmp_path, ['home', 'work'])
    assert 'home' in sl._account_bit()


# ── strict xfails: source defects ───────────────────────────────────────────

@pytest.mark.xfail(strict=True, reason="sessions.py:201 _tok passes float('inf') "
                   "through (isinstance float), so one Infinity token count makes "
                   "the session total infinite")
def test_infinite_token_count_is_not_a_finite_count():
    assert math.isfinite(sessions._tok(float('inf')))


@pytest.mark.xfail(strict=True, reason="stats.py:73 _cost_table accepts NaN and inf "
                   "rates from the settings file, so every estimate is NaN or inf")
@pytest.mark.parametrize('rate', [float('nan'), float('inf')], ids=['nan', 'inf'])
def test_non_finite_user_rate_is_refused(monkeypatch, rate):
    monkeypatch.setattr(stats, 'load_settings',
                        lambda: {'cost_table': {'custom': {'in': rate, 'out': 1.0}}})
    cost, _exact = stats.estimate_cost({'custom': {'in': 1000}})
    assert math.isfinite(cost)


@pytest.mark.xfail(strict=True, reason="stats.py:175 estimate_cost multiplies a 400-digit "
                   "int by a float and raises OverflowError")
def test_huge_int_token_count_prices_without_raising():
    cost, _exact = stats.estimate_cost({'claude-opus-5': {'in': 10 ** 400}})
    assert math.isfinite(cost) or cost == math.inf


@pytest.mark.xfail(strict=True, reason="stats.py:345 and stats.py:541 build "
                   "timedelta(days=...) from the day count, so a huge window raises "
                   "OverflowError instead of refusing")
def test_huge_day_window_is_refused_or_clamped_not_raised():
    stats.usage_by_day([], days=10 ** 9, silent=True)


@pytest.mark.xfail(strict=True, reason="stats.py:345 assemble_breakdown builds "
                   "timedelta(days=...) from the day count and overflows on 10**9")
def test_huge_breakdown_window_is_refused_or_clamped_not_raised():
    stats.assemble_breakdown([], days=10 ** 9, silent=True)


@pytest.mark.xfail(strict=True, reason="usage.py:112 returns the spend percent unchecked "
                   "(`or 0` keeps NaN and non-numbers), so the poll stores a non-number")
@pytest.mark.parametrize('pct', [float('nan'), 'abc'], ids=['nan', 'string'])
def test_spend_percent_is_a_finite_number(pct):
    got = usage._spend_of({'spend': {'enabled': True, 'percent': pct,
                                     'used': {'amount_minor': 100}}})
    assert isinstance(got['pct'], (int, float)) and math.isfinite(got['pct'])


@pytest.mark.xfail(strict=True, reason="versions.py:116 keeps only the digits of a "
                   "pre-release tag, so alpha, beta and rc of one release sort equal "
                   "or in the wrong order")
@pytest.mark.parametrize('lower,higher', [
    ('2.0.0-alpha.2', '2.0.0-beta.1'),
    ('2.0.0-beta.1', '2.0.0-rc.1'),
], ids=['alpha-below-beta', 'beta-below-rc'])
def test_prerelease_names_order_alpha_beta_rc(lower, higher):
    assert versions._ver_key(lower) < versions._ver_key(higher)


@pytest.mark.xfail(strict=True, reason="statusline.py:160 prints the account name with no "
                   "render.clean, so a hand-edited name carries an OSC into the statusline")
def test_account_name_in_statusline_is_inert_text(monkeypatch, tmp_path):
    _accounts(monkeypatch, tmp_path, ['work' + _PWN, 'home'])
    assert '\x1b]0;pwned' not in sl._account_bit()


@pytest.mark.xfail(strict=True, reason="statusline.py:350 prints the successor account "
                   "name with no render.clean, so a hand-edited name carries an OSC")
def test_successor_name_in_continue_row_is_inert_text(monkeypatch, tmp_path):
    dirs = _accounts(monkeypatch, tmp_path, ['home', 'work' + _PWN])
    monkeypatch.setattr(rotate, 'enabled', lambda: True)
    monkeypatch.setattr(rotate, 'hands_off', lambda: False)
    monkeypatch.setattr(rotate, 'next_account', lambda exclude=None: dirs[1][1])
    out = sl._rotate_bit({'rate_limits': {'five_hour': {'used_percentage': 99}},
                          'session_id': 'sid'})
    assert '\x1b]0;pwned' not in out
