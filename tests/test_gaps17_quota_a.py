"""quota.py headroom, rotation gate, limit classifiers, latch and reset
(quota.py 316-440). Account state, token reads, rotation settings and the latch
file are faked or written under tmp_path; no subprocess, no network, no real
config dir.
"""

import json
import os
import time

import pytest

from claude_sessions import config as _c
from claude_sessions import quota, rotate, usage


@pytest.fixture(autouse=True)
def _isolated(monkeypatch, tmp_path):
    monkeypatch.setattr(_c, 'settings_file', str(tmp_path / 'archeus.json'))
    quota.reset()
    yield
    quota.reset()


def _accounts(monkeypatch, entries, *, reasons=(), disabled=(), no_token=(),
              expired=(), pcts=None):
    """entries: [(name, cfgdir)] in config order."""
    pcts = pcts or {}
    monkeypatch.setattr(_c, 'all_config_dirs', lambda: list(entries))
    monkeypatch.setattr(quota, 'reason',
                        lambda cfgdir=None: 'limit full' if cfgdir in reasons else '')
    monkeypatch.setattr(quota, 'worst_window',
                        lambda cfgdir=None: (pcts.get(cfgdir, 0.0), 'session', ''))
    monkeypatch.setattr(usage, '_read_token',
                        lambda cfgdir=None: None if cfgdir in no_token else 'tok')
    monkeypatch.setattr(usage, '_token_expired',
                        lambda cfgdir=None: cfgdir in expired)
    monkeypatch.setattr(rotate, 'is_enabled',
                        lambda cfgdir=None: cfgdir not in disabled)


def _write_latch(entries):
    with open(quota.latch_file(), 'w', encoding='utf-8') as f:
        json.dump(entries, f)
    quota._latch = (0.0, {})


def test_headroom_filters_and_sorts(monkeypatch, tmp_path):
    a, b, c, d, e, f, g = (str(tmp_path / n) for n in 'abcdefg')
    _accounts(monkeypatch,
              [('a', a), ('b', b), ('c', c), ('d', d), ('e', e), ('f', f), ('g', g)],
              reasons={c}, disabled={b}, no_token={d}, expired={e},
              pcts={f: 40.0, g: 10.0})
    assert quota.headroom(exclude=a) == [('g', g, 10.0), ('f', f, 40.0)]

    def boom():
        raise RuntimeError('config unreadable')
    monkeypatch.setattr(_c, 'all_config_dirs', boom)
    assert quota.headroom() == []


def test_headroom_without_exclude_keeps_active(monkeypatch, tmp_path):
    a, b = str(tmp_path / 'a'), str(tmp_path / 'b')
    _accounts(monkeypatch, [('a', a), ('b', b)], pcts={a: 5.0, b: 60.0})
    assert quota.headroom() == [('a', a, 5.0), ('b', b, 60.0)]
    assert quota.headroom(exclude=b) == [('a', a, 5.0)]


def test_headroom_exclude_normalised_spelling(monkeypatch, tmp_path):
    active = str(tmp_path / 'Acct')
    other = str(tmp_path / 'other')
    _accounts(monkeypatch, [('a', active), ('b', other)], pcts={other: 20.0})
    monkeypatch.setattr(os.path, 'normcase', lambda p: p.lower())
    spelled = str(tmp_path / 'acct') + os.sep
    assert quota.headroom(exclude=spelled) == [('b', other, 20.0)]


def test_rotation_allows_fails_open(monkeypatch, tmp_path):
    cfg = str(tmp_path / 'a')

    def boom(cfgdir=None):
        raise RuntimeError('settings unreadable')
    monkeypatch.setattr(rotate, 'is_enabled', boom)
    assert quota._rotation_allows(cfg) is True
    monkeypatch.setattr(rotate, 'is_enabled', lambda cfgdir=None: False)
    assert quota._rotation_allows(cfg) is False


@pytest.mark.parametrize('marker', quota._LIMIT_MARKERS)
def test_every_limit_marker_is_a_limit_error(marker):
    assert quota.is_limit_error(f'refused: {marker}')


def test_limit_error_status_shape_not_prose():
    assert quota.is_limit_error('{"apiErrorStatus":429}')
    assert quota.is_limit_error('status: 429')
    assert not quota.is_limit_error('wrote 429 lines to quota.py')


def test_window_limit_excludes_short_rate_limits():
    assert quota.is_window_limit("You've hit your session limit · resets 2:30am")
    assert quota.is_window_limit('weekly limit reached')
    assert quota.is_window_limit('you are out of quota')
    assert not quota.is_window_limit('rate limit, retry in 5s')
    assert not quota.is_window_limit('429 too many requests')


def test_window_limited_latch_and_observed(tmp_path):
    a, b, c = (str(tmp_path / n) for n in 'abc')
    future = time.time() + 600
    quota._window_observed[quota._key(c)] = future
    _write_latch({quota._key(a): {'until': future, 'window': True},
                  quota._key(b): {'until': future, 'window': False}})
    assert quota.window_limited(c) is True
    assert quota.window_limited(a) is True
    assert quota.window_limited(b) is False


def test_note_failure_latches_only_claude_limits(tmp_path):
    a = str(tmp_path / 'a')
    env = {'CLAUDE_CONFIG_DIR': a}
    claude = ['claude', '-p', 'x']

    quota.note_failure(claude, env, 'all good')
    assert quota._observed == {}
    assert not os.path.exists(quota.latch_file())

    quota.note_failure(['codex', 'exec', 'x'], {'CODEX_HOME': a},
                       'usage limit reached')
    assert quota._observed == {}

    quota.note_failure(claude, env, 'rate limit, retry in 5s')
    assert quota._key(a) in quota._observed
    assert quota._key(a) not in quota._window_observed

    quota.note_failure(claude, env, 'You have hit your weekly limit')
    assert quota._key(a) in quota._window_observed
    with open(quota.latch_file(), encoding='utf-8') as f:
        latched = json.load(f)
    assert latched[quota._key(a)]['window'] is True


def test_forget_clears_one_account_only(tmp_path):
    a, b = str(tmp_path / 'a'), str(tmp_path / 'b')
    quota.note_limit(a, window=True)
    quota.note_limit(b, window=True)
    quota._decided[quota._key(a)] = ('x', time.time() + 900)
    quota._decided[quota._key(b)] = ('y', time.time() + 900)

    quota.forget(a)

    for store in (quota._observed, quota._decided, quota._window_observed):
        assert quota._key(a) not in store
        assert quota._key(b) in store
    with open(quota.latch_file(), encoding='utf-8') as f:
        assert list(json.load(f)) == [quota._key(b)]


def test_forget_survives_a_write_error(monkeypatch, tmp_path):
    a = str(tmp_path / 'a')
    quota.note_limit(a, window=True)

    def boom(path, obj, **kw):
        raise OSError('disk full')
    monkeypatch.setattr(_c, 'write_json_atomic', boom)
    quota.forget(a)
    assert quota._key(a) not in quota._observed


def test_reset_clears_memory_and_disk(tmp_path):
    a = str(tmp_path / 'a')
    quota.note_limit(a, window=True)
    quota._decided[quota._key(a)] = ('x', time.time() + 900)
    assert os.path.exists(quota.latch_file())

    quota.reset()

    assert quota._observed == {}
    assert quota._decided == {}
    assert quota._window_observed == {}
    assert quota._latch == (0.0, {})
    assert not os.path.exists(quota.latch_file())
    quota.reset()
