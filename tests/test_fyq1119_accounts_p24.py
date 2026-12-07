"""fyq1119: P24 accounts review items S3, S6, S7, N2 and the S2 owner pin."""

import io
import json
import os
import sys

import pytest

from claude_sessions import accounts
from claude_sessions import config as _c
from claude_sessions import quota, rotate, usage

EXE = os.path.join('C:', 'bin', 'claude.exe')


@pytest.fixture(autouse=True)
def _isolated(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'default-claude'))
    quota.reset()
    from claude_sessions import events
    monkeypatch.setattr(events, 'path', lambda: str(tmp_path / 'events.jsonl'))


def _hook():
    with pytest.MonkeyPatch.context() as p:
        p.setattr(sys, 'stdout', io.StringIO())
        from claude_sessions import limit_hook
    return limit_hook


def _account(tmp_path, name, pct):
    d = tmp_path / name
    d.mkdir(exist_ok=True)
    (d / '.credentials.json').write_text(json.dumps(
        {'claudeAiOauth': {'accessToken': 'FAKE-TOKEN-' + name,
                           'expiresAt': 9999999999000}}), encoding='utf-8')
    data = {'limits': [{'kind': 'session', 'percent': pct,
                        'resets_at': '2026-09-01T15:00:00Z'}]}
    usage._acct_state[str(d)] = {'name': name, 'status': 'ok', 'data': data}
    return str(d)


# ── S3: the offer names and excludes the account that ran out ──

def test_offer_names_the_account_the_transcript_sits_in(monkeypatch, tmp_path):
    a, b, default = str(tmp_path / 'alpha'), str(tmp_path / 'beta'), str(tmp_path / 'default')
    transcript = os.path.join(a, 'projects', 'p', 's1.jsonl')
    monkeypatch.setattr(_c, 'config_dir', default)
    monkeypatch.setattr(_c, 'all_config_dirs',
                        lambda: [('default', default), ('alpha', a), ('beta', b)])
    monkeypatch.setattr(rotate, 'enabled', lambda: True)
    monkeypatch.setattr(rotate, 'hands_off', lambda: False)
    monkeypatch.setattr(rotate, 'recently_offered', lambda sid: False)
    monkeypatch.setattr(rotate, 'spent', lambda cfgdir=None: False)
    monkeypatch.setattr(quota, 'mark_offered', lambda sid: True)
    monkeypatch.setattr(quota, 'headroom', lambda exclude=None: [
        ('beta', b, 10.0), ('alpha', a, 100.0)])
    notes = []
    monkeypatch.setattr(rotate, '_notify', lambda title, msg: notes.append((title, msg)))
    monkeypatch.setattr(rotate, '_log', lambda *a, **k: None)

    assert rotate.offer(str(tmp_path), transcript, 's1', why='x') == (False, 'offered beta')
    assert notes == [('alpha has run out', notes[0][1])]
    assert 'beta' in notes[0][1]


# ── S6: a short rate limit latches a short observation, not a plan window ──

def _latch_calls(monkeypatch, tmp_path, error):
    hook = _hook()
    calls = []
    monkeypatch.setattr(quota, 'note_limit',
                        lambda cfgdir=None, window=True, ttl=None: calls.append((cfgdir, window)))
    monkeypatch.setattr(rotate, 'offer', lambda *a, **k: None)
    acct = str(tmp_path / 'acct')
    transcript = os.path.join(acct, 'projects', 'p', 's1.jsonl')
    hook.handle({'cwd': str(tmp_path), 'session_id': 's1', 'transcript_path': transcript,
                 **error})
    return acct, calls


def test_a_short_rate_limit_latches_no_plan_window(monkeypatch, tmp_path):
    acct, calls = _latch_calls(monkeypatch, tmp_path,
                               {'error': 'rate_limit', 'error_details': '429 Too Many Requests'})
    assert calls == [(acct, False)]


def test_a_plan_window_refusal_still_latches_a_window(monkeypatch, tmp_path):
    acct, calls = _latch_calls(monkeypatch, tmp_path,
                               {'error': 'rate_limit', 'error_details': 'Claude usage limit reached'})
    assert calls == [(acct, True)]


# ── S7: one profile check for the GUI and the TUI add ──

def test_add_dir_ok_refuses_a_home_outside_the_user_profile(monkeypatch, tmp_path):
    profile = str(tmp_path / 'profile')
    monkeypatch.setattr(_c, '_USERPROFILE', profile)
    assert _c.add_dir_ok(os.path.join(profile, '.claude-work'))
    assert not _c.add_dir_ok(str(tmp_path / 'elsewhere'))


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: the TUI add (accounts._add_account) does not call config.add_dir_ok, so it saves '
    'a home outside %USERPROFILE% that the GUI refuses. Fixing it breaks the pinned order in '
    'tests/test_gaps27_accounts_a.py (mkdir failure message), so owner to decide. '
    'See .collab/runs/triage-fyq1119.md'))
def test_tui_add_refuses_a_home_outside_the_user_profile(monkeypatch, tmp_path):
    profile = str(tmp_path / 'profile')
    outside = str(tmp_path / 'elsewhere' / '.claude-work')
    monkeypatch.setattr(_c, '_USERPROFILE', profile)
    answers = iter(['work', outside])
    monkeypatch.setattr(accounts, 'text_input', lambda *a, **k: next(answers))
    monkeypatch.setattr(accounts, 'confirm', lambda *a, **k: False)
    flashes = []
    monkeypatch.setattr(accounts, 'flash', lambda msg, **k: flashes.append((msg, k)))
    saved = []
    monkeypatch.setattr(_c, 'save_settings', lambda s: saved.append(s) or True)
    accounts._add_account({'accounts': []})
    assert saved == []
    assert not os.path.exists(outside)
    assert flashes and flashes[0][1].get('ok') is False


def test_gui_add_refuses_a_home_outside_the_user_profile(monkeypatch, tmp_path):
    from claude_sessions import gui_api
    profile = str(tmp_path / 'profile')
    outside = str(tmp_path / 'elsewhere' / '.claude-work')
    monkeypatch.setattr(_c, '_USERPROFILE', profile)
    saved = []
    monkeypatch.setattr(_c, 'save_settings', lambda s: saved.append(s) or True)
    r = gui_api.api_accounts_post({}, {'action': 'add', 'name': 'work', 'dir': outside})
    assert r == {'ok': False, 'error': 'the home must be under your user profile'}
    assert saved == [] and not os.path.exists(outside)


# ── N2: a cached switch target is dropped once it leaves rotation ──

def test_a_cached_switch_is_dropped_once_its_account_leaves_rotation(monkeypatch, tmp_path):
    a = _account(tmp_path, 'a', 100)
    b = _account(tmp_path, 'b', 10)
    monkeypatch.setattr(_c, 'all_config_dirs', lambda: [('a', a), ('b', b)])
    monkeypatch.setattr(_c, 'load_settings', lambda: {'headless_quota': 'auto'})
    args = [EXE, '-p', 'x']

    env, why = quota.preflight(args, _c.account_env(a))
    assert why == '' and env['CLAUDE_CONFIG_DIR'] == b

    norm = os.path.normcase(os.path.realpath(b))
    monkeypatch.setattr(rotate, 'is_enabled',
                        lambda cfgdir=None: os.path.normcase(os.path.realpath(cfgdir or '')) != norm)
    env, why = quota.preflight(args, _c.account_env(a))
    assert env['CLAUDE_CONFIG_DIR'] != b
    assert why != ''


# ── S2: owner pin, not fixed ──

@pytest.mark.xfail(strict=True, reason=(
    'OWNER: an ambient ANTHROPIC_BASE_URL turns the quota guard off (quota.py preflight '
    'and note_failure), and account_env keeps it. Popping it would break a user gateway '
    'set in the shell; owner to choose. See .collab/runs/triage-fyq1119.md'))
def test_account_env_drops_an_ambient_base_url_for_a_plain_claude_launch(monkeypatch, tmp_path):
    monkeypatch.setenv('ANTHROPIC_BASE_URL', 'http://127.0.0.1:9')
    assert 'ANTHROPIC_BASE_URL' not in _c.account_env(str(tmp_path / 'a'))
