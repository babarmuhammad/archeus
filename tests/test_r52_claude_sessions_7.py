"""R52 probes for claude_sessions/rotate.py (threshold and usage figures read from
settings and quota) and versions.py (pre-release ordering and same-version matching).

Every probe is a branch no test_r52 file names. Settings come from a monkeypatched
loader; nothing is read from or written to the real account.
"""

import math

import pytest

from claude_sessions import ccsettings
from claude_sessions import hooks
from claude_sessions import rotate
from claude_sessions import versions


@pytest.mark.parametrize('raw, want', [
    (True, rotate.THRESHOLD_DEFAULT),
    ('not a number', rotate.THRESHOLD_DEFAULT),
    (float('nan'), rotate.THRESHOLD_DEFAULT),
    (float('inf'), rotate.THRESHOLD_DEFAULT),
    ('0', rotate._MIN_THRESHOLD),
    (250, 100.0),
    ('75', 75.0),
])
def test_a_threshold_read_from_settings_is_clamped_or_defaulted(monkeypatch, raw, want):
    monkeypatch.setattr(rotate, '_settings', lambda: {'rotate_threshold': raw})
    assert rotate.threshold() == want


@pytest.mark.parametrize('value', [True, False, 'x', None, float('nan')])
def test_a_usage_figure_that_is_not_a_real_number_is_unknown(value):
    assert rotate._figure(value) is None


def test_a_usage_figure_of_a_real_number_is_kept_as_a_float():
    assert rotate._figure(42) == 42.0
    assert rotate._figure(12.5) == 12.5


@pytest.mark.parametrize('lo, hi', [
    ('4.8.4-alpha.1', '4.8.4-beta.1'),
    ('4.8.4-beta.1', '4.8.4-rc.1'),
    ('4.8.4-rc.1', '4.8.4'),
    ('4.8.3', '4.8.4-alpha.1'),
])
def test_a_pre_release_sorts_below_its_release_and_alpha_below_beta(lo, hi):
    assert versions._ver_key(lo) < versions._ver_key(hi)


def test_a_v_prefix_and_surrounding_space_are_one_version():
    assert versions._same_version(' 4.8.4 ', 'v4.8.4') is True
    assert versions._same_version('4.8.4', '4.8.5') is False


@pytest.mark.xfail(strict=True, raises=AssertionError, reason='owner question 92: ccsettings.py _set_path (:153-163) replaces a non-object parent such as permissions: "oops" with {} and drops the user value without a word')
def test_a_write_under_a_non_object_parent_does_not_silently_drop_the_value(monkeypatch):
    saved = {}
    monkeypatch.setattr(hooks, '_load', lambda cfgdir=None: {'permissions': 'oops'})
    monkeypatch.setattr(hooks, '_unreadable', lambda cfgdir=None: False)
    monkeypatch.setattr(hooks, '_save', lambda d, cfgdir=None: saved.update(d) or True)
    ok, _msg = ccsettings.write('permissions.defaultMode', 'acceptEdits', cfgdir='x')
    assert ok is False or saved.get('permissions') == 'oops'


def test_a_short_sha_matches_the_full_sha_it_prefixes():
    full = 'ab12cd34ef56' + '0' * 28
    assert versions._same_version('ab12cd34ef56', full) is True
    assert versions._same_version('ab12cd34ef56', 'ff' * 20) is False
