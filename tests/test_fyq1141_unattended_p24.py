"""fyq1141 (P24 review fa6d5c19): unattended Plan->Execute and automode fixes.

One test per fixed item. Fake executables and temp homes only; nothing spawns Claude.
"""

import os

import pytest

from claude_sessions import config, gui_api, launch, plan_execute, ui
from claude_sessions import automode, harnesses

BEARER_NAMES = ('ANTHROPIC_API_KEY', 'CLAUDE_CODE_OAUTH_TOKEN', 'ANTHROPIC_AUTH_TOKEN')


@pytest.fixture
def fake_claude(monkeypatch):
    monkeypatch.setattr(config, 'get_claude_exe', lambda: 'C:/fake/claude.exe')
    monkeypatch.setattr(plan_execute, 'save_plan', lambda text, path: True)
    monkeypatch.setattr(plan_execute, 'plan_store_path', lambda: 'unused.json')


@pytest.fixture
def parent_secrets(monkeypatch):
    for k in BEARER_NAMES:
        monkeypatch.setenv(k, 'DUMMY')
    monkeypatch.setenv('FAKE_PARENT_SECRET', 'DUMMY')


# 1. an account launch pops the bearer tokens, not only the API key
def test_account_env_drops_the_bearer_tokens_for_a_claude_home(tmp_path, parent_secrets):
    env = config.account_env(str(tmp_path / 'acct'))
    for k in BEARER_NAMES:
        assert k not in env, k
    assert env['CLAUDE_CONFIG_DIR'] == str(tmp_path / 'acct')


# 2. plan and council children get the account env even with no account picked
def test_plan_child_gets_the_account_env_when_no_account_is_picked(fake_claude, parent_secrets,
                                                                   monkeypatch, tmp_path):
    seen = {}

    def fake_run(args, prompt, label, msg, timeout, cwd, env):
        seen['env'] = env
        return 'PLAN', False

    monkeypatch.setattr(ui, 'run_with_progress_stdin', fake_run)
    assert plan_execute._plan('task', 'claude-opus-5', str(tmp_path), '', '') == 'PLAN'
    assert seen['env'] == config.account_env(None)
    for k in BEARER_NAMES:
        assert k not in seen['env'], k


def test_council_child_gets_the_account_env_when_no_account_is_picked(fake_claude, parent_secrets,
                                                                      monkeypatch, tmp_path):
    seen = {}

    def fake_cancellable(args, input_text=None, cwd=None, env=None, timeout=None):
        seen['env'] = env
        return 'OUT'

    monkeypatch.setattr(gui_api, '_run_cancellable', fake_cancellable)
    assert plan_execute._headless('claude-opus-5', 'p', str(tmp_path)) == 'OUT'
    assert seen['env'] == config.account_env(None)
    for k in BEARER_NAMES:
        assert k not in seen['env'], k


# 7. ARCHEUS_PLAN_TIMEOUT wins over the settings default
def test_plan_timeout_env_var_wins_over_the_settings_default(monkeypatch):
    monkeypatch.setenv('ARCHEUS_PLAN_TIMEOUT', '7')
    monkeypatch.setattr(config, 'load_settings', lambda: {'plan_timeout_sec': 900})
    assert plan_execute._plan_timeout() == 7


def test_plan_timeout_settings_value_still_used_without_the_env_var(monkeypatch):
    monkeypatch.delenv('ARCHEUS_PLAN_TIMEOUT', raising=False)
    monkeypatch.setattr(config, 'load_settings', lambda: {'plan_timeout_sec': 321})
    assert plan_execute._plan_timeout() == 321


# 8. a value that starts with a dash or holds a control character never reaches argv
def test_plan_refuses_a_model_that_starts_with_a_dash(fake_claude, monkeypatch, tmp_path):
    called = []
    monkeypatch.setattr(ui, 'run_with_progress_stdin', lambda *a, **k: called.append(a) or ('', False))
    with pytest.raises(RuntimeError):
        plan_execute._plan('task', '--dangerously-skip-permissions', str(tmp_path), '', '')
    assert called == []


def test_plan_refuses_an_effort_with_a_control_character(fake_claude, monkeypatch, tmp_path):
    called = []
    monkeypatch.setattr(ui, 'run_with_progress_stdin', lambda *a, **k: called.append(a) or ('', False))
    with pytest.raises(RuntimeError):
        plan_execute._plan('task', 'claude-opus-5', str(tmp_path), 'high\nx', '')
    assert called == []


def test_council_refuses_a_model_that_starts_with_a_dash(fake_claude, monkeypatch, tmp_path):
    called = []
    monkeypatch.setattr(gui_api, '_run_cancellable', lambda *a, **k: called.append(a) or '')
    with pytest.raises(RuntimeError):
        plan_execute._headless('--bad', 'p', str(tmp_path))
    assert called == []


def test_launch_value_refuses_any_control_character():
    with pytest.raises(RuntimeError):
        launch._value('model', 'a\tb')
    with pytest.raises(RuntimeError):
        launch._value('model', 'a\x7fb')
    assert launch._value('model', 'claude-opus-5') == 'claude-opus-5'


# 5. the automode endpoints refuse a folder archeus does not know
def test_automode_set_refuses_an_unknown_folder(tmp_path, monkeypatch):
    outside = tmp_path / 'not-an-account'
    outside.mkdir()
    monkeypatch.setattr(harnesses, '_homes', lambda: [])
    with pytest.raises(gui_api.BadRequest):
        gui_api.api_automode_set({}, {'cfgdir': str(outside), 'mode': 'bypassPermissions'})
    assert not (outside / 'settings.json').exists()


def test_automode_config_refuses_an_unknown_folder(tmp_path, monkeypatch):
    outside = tmp_path / 'not-an-account'
    outside.mkdir()
    monkeypatch.setattr(harnesses, '_homes', lambda: [])
    called = []
    monkeypatch.setattr(automode, 'config_json', lambda cfgdir=None: called.append(cfgdir) or (True, {}))
    with pytest.raises(gui_api.BadRequest):
        gui_api.api_automode_config({}, {'cfgdir': str(outside)})
    assert called == []


def test_plan_job_refuses_an_unknown_account(tmp_path, monkeypatch):
    outside = tmp_path / 'not-an-account'
    outside.mkdir()
    monkeypatch.setattr(harnesses, '_homes', lambda: [])
    for kind in ('plan_make', 'plan_launch', 'plan_replan'):
        with pytest.raises(gui_api.BadRequest):
            gui_api.api_job_start({}, {'kind': kind, 'account': str(outside)})
