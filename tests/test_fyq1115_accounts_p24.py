"""P24 accounts fixes (card fyq1115): usage fail-open, alias homes, API key
shadowing at spawn, window latch length, relative homes, active-account list.

Fake homes under tmp_path, FAKE-TOKEN credentials only, spawns recorded and
never run. The junction test is skipped off Windows.
"""

import subprocess
import sys
from types import SimpleNamespace

import pytest

from claude_sessions import automode
from claude_sessions import config as _c
from claude_sessions import accounts, plan_execute, quota, rotate, usage
from claude_sessions import gui_api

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


def _poll(cfg, status, pct, resets_at=None):
    usage._acct_state[cfg] = {
        'name': 'acct', 'status': status, 'fetched_at': T0,
        'data': {'limits': [{'kind': 'session', 'percent': pct, 'resets_at': resets_at}]}}


# R1: a failed poll keeps the last known figure. OWNER: conflicts with the pinned
# fail-open contract in test_gaps27_cs_quota_a and test_gaps27_cs_rotate_a, so it
# is not changed here. Recommendation: keep last-good data for worst_window and
# fail open only when no poll ever succeeded.
@pytest.mark.xfail(strict=True, reason='OWNER: a failed poll reads 0 pct; keep last-good data (quota.worst_window:431)')
def test_failed_poll_keeps_last_known_usage(clock, tmp_path):
    cfg = str(tmp_path / 'acct')
    _poll(cfg, 'ok', 100)
    _poll(cfg, 'rate_limited', 100)
    assert quota.worst_window(cfg)[0] == 100.0
    assert quota.reason(cfg) == 'session limit full'


def test_poll_failure_with_no_data_ever_seen_fails_open(clock, tmp_path):
    cfg = str(tmp_path / 'acct')
    usage._acct_state[cfg] = {'name': 'acct', 'status': 'error'}
    assert quota.worst_window(cfg) == (0.0, '', '')
    assert quota.reason(cfg) == ''


# R2: a second spelling of the same home is the same account
def test_named_dirs_dedupes_a_second_spelling(tmp_path):
    home = tmp_path / 'home'
    home.mkdir()
    spelled = str(home / '..' / 'home')
    out = _c.named_dirs('default', str(home), [{'name': 'x', 'dir': spelled}])
    assert len(out) == 1


def test_latch_on_a_home_covers_its_junction(clock, tmp_path):
    if not sys.platform.startswith('win'):
        pytest.skip('junction via mklink /J is Windows only')
    real = tmp_path / 'claude-a'
    real.mkdir()
    link = tmp_path / 'claude-a-link'
    subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(real)],
                   check=True, capture_output=True)
    quota.note_limit(str(real), window=True)
    assert quota.reason(str(link)) == 'account rate-limited by Claude'
    assert quota.window_limited(str(link))
    assert quota._key(str(link)) == quota._key(str(real))
    assert rotate._norm(str(link)) == rotate._norm(str(real))


# R3: spawned claude never inherits a parent API key
def test_automode_run_drops_the_api_key(monkeypatch, tmp_path):
    monkeypatch.setenv('ANTHROPIC_API_KEY', 'FAKE-KEY')
    seen = {}
    monkeypatch.setattr(automode, '_claude', lambda: 'claude.exe')

    def fake_run(args, env=None, timeout=None, **k):
        seen['env'] = env
        return SimpleNamespace(stdout='{}', stderr='', returncode=0)
    monkeypatch.setattr(automode.proc, 'run', fake_run)
    cfg = str(tmp_path / 'claude-a')
    automode._run('defaults', cfgdir=cfg)
    assert 'ANTHROPIC_API_KEY' not in seen['env']
    assert seen['env']['CLAUDE_CONFIG_DIR'] == cfg


def test_plan_execute_headless_drops_the_api_key(monkeypatch, tmp_path):
    monkeypatch.setenv('ANTHROPIC_API_KEY', 'FAKE-KEY')
    monkeypatch.setattr(_c, 'get_claude_exe', lambda: 'claude.exe')
    seen = {}

    def fake_cancellable(args, input_text=None, cwd=None, env=None, timeout=None):
        seen['env'] = env
        return ''
    monkeypatch.setattr(gui_api, '_run_cancellable', fake_cancellable)
    cfg = str(tmp_path / 'claude-a')
    plan_execute._headless('m', 'hi', str(tmp_path), cfgdir=cfg)
    assert 'ANTHROPIC_API_KEY' not in seen['env']
    assert seen['env']['CLAUDE_CONFIG_DIR'] == cfg


# S1: a window limit lasts until the window resets
def test_window_latch_lasts_until_the_reset(clock, tmp_path):
    cfg = str(tmp_path / 'acct')
    reset_iso = '2030-01-01T00:00:00+00:00'
    reset_ts = 1893456000.0          # 2030-01-01T00:00:00Z
    _poll(cfg, 'ok', 100, resets_at=reset_iso)
    quota.note_limit(cfg, window=True)
    clock[0] = T0 + 901              # past the 15 minute observation TTL
    assert quota.window_limited(cfg)
    clock[0] = reset_ts + 1
    assert not quota.window_limited(cfg)


def test_window_latch_without_a_known_reset_keeps_900_seconds(clock, tmp_path):
    cfg = str(tmp_path / 'acct')
    quota.note_limit(cfg, window=True)
    clock[0] = T0 + 901
    assert not quota.window_limited(cfg)


# S4: a relative home is refused, never resolved against the cwd
def test_relative_home_is_not_loaded(tmp_path):
    out = _c.named_dirs('default', str(tmp_path), [{'name': 'rel', 'dir': 'work-home'}])
    assert [n for n, _ in out] == ['default']


# S5: the account list marks the one in force
def test_accounts_list_marks_the_env_account(monkeypatch, tmp_path):
    saved = str(tmp_path / 'claude-a')
    env_dir = str(tmp_path / 'claude-b')
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', env_dir)
    s = {'claude_config_dir': saved,
         'accounts': [{'name': 'a', 'dir': saved}, {'name': 'b', 'dir': env_dir}]}
    rows = {name: active for name, _d, active in accounts._accounts(s)}
    assert rows == {'default': False, 'a': False, 'b': True}
