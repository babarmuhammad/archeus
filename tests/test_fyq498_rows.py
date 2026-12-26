"""fyq498 rows: logbash_hook failure records (G102) and plan_execute.run
provider and exec-launch handling (G104). Seams: store.workdir -> tmp_path,
redact identity, sys.stdin -> StringIO, config/ui/subprocess stubbed. No model
call, no network, no real archeus home.
"""

import io
import json
import os
import sys

import pytest

from claude_sessions import automode
from claude_sessions import config
from claude_sessions import diffview
from claude_sessions import logbash_hook as lb
from claude_sessions import omniroute
from claude_sessions import plan_execute
from claude_sessions import render
from claude_sessions import sessions
from claude_sessions import store
from claude_sessions import ui


@pytest.fixture(autouse=True)
def _isolated_home(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setattr(store, 'workdir', lambda cwd: str(tmp_path))
    monkeypatch.setattr(automode, 'record', lambda *a: None)
    import archeus.core.redact as redact_mod
    monkeypatch.setattr(redact_mod, 'redact', lambda s: s)


def _feed(monkeypatch, payload):
    monkeypatch.setattr(sys, 'stdin', io.StringIO(json.dumps(payload)))


def _log_lines(tmp_path):
    p = os.path.join(str(tmp_path), 'bash-log.txt')
    if not os.path.exists(p):
        return []
    with open(p, encoding='utf-8') as f:
        return f.read().splitlines()


def test_failed_bash_command_is_labelled_not_logged_as_success(monkeypatch, tmp_path):
    _feed(monkeypatch, {'hook_event_name': 'PostToolUseFailure', 'cwd': str(tmp_path),
                        'tool_name': 'Bash', 'tool_input': {'command': 'git push'}})
    assert lb.main([]) == 0
    assert _log_lines(tmp_path) == ['[failed Bash] git push']


def test_failed_non_bash_tool_is_logged(monkeypatch, tmp_path):
    _feed(monkeypatch, {'hook_event_name': 'PostToolUseFailure', 'cwd': str(tmp_path),
                        'tool_name': 'Read', 'tool_input': {'file_path': 'a.py'}})
    assert lb.main([]) == 0
    assert _log_lines(tmp_path) == ['[failed Read] a.py']


def test_successful_bash_command_keeps_plain_line(monkeypatch, tmp_path):
    _feed(monkeypatch, {'hook_event_name': 'PostToolUse', 'cwd': str(tmp_path),
                        'tool_name': 'Bash', 'tool_input': {'command': 'git status'}})
    assert lb.main([]) == 0
    assert _log_lines(tmp_path) == ['git status']


@pytest.fixture
def plan_run(monkeypatch, tmp_path):
    rec = {'provider_models': [], 'launched': [], 'flash': []}
    monkeypatch.setattr(config, 'get_claude_exe', lambda: 'C:/fake/claude.exe')
    monkeypatch.setattr(config, 'load_settings', lambda: {})
    monkeypatch.setattr(config, 'all_config_dirs', lambda: [('default', str(tmp_path / 'acct'))])
    monkeypatch.setattr(sessions, 'load_add_dirs', lambda folder: [])
    monkeypatch.setattr(sessions, 'read_extra_paths', lambda folder: [])
    monkeypatch.setattr(ui, '_cls', lambda: None)
    monkeypatch.setattr(ui, 'menu', lambda items, title, **k: None)
    monkeypatch.setattr(ui, 'text_input', lambda prompt, default='': 'build it')
    monkeypatch.setattr(ui, 'confirm', lambda q, **k: False)
    monkeypatch.setattr(ui, 'flash', lambda msg, **k: rec['flash'].append(msg))
    monkeypatch.setattr(diffview, 'confirm', lambda old, new, title: True)
    monkeypatch.setattr(render, 'screen_restore', lambda: None)
    monkeypatch.setattr(render, 'screen_init', lambda: None)
    monkeypatch.setattr('time.sleep', lambda s: None)
    monkeypatch.setattr(plan_execute, '_plan', lambda *a, **k: '1. do the first step in detail\n2. verify it')
    monkeypatch.setattr(plan_execute, 'PLAN_FILE', os.path.join('.archeus', 'plan-latest.md'))
    monkeypatch.setattr(plan_execute, 'plan_review_loop', lambda plan, title='': plan)
    return rec


def _project(tmp_path):
    proj = tmp_path / 'proj'
    proj.mkdir()
    return str(proj)


def test_model_less_profile_still_routes_through_its_provider(plan_run, monkeypatch, tmp_path):
    prof = {'name': 'lab', 'base_url': 'http://127.0.0.1:9999', 'model': ''}
    monkeypatch.setattr(config, 'active_provider', lambda s=None: prof)
    asked = []

    def provider_env(p, model=None):
        # the real provider_env returns {} for a profile with no model unless a model is passed
        asked.append(model)
        return {'ANTHROPIC_BASE_URL': 'http://127.0.0.1:9999'} if model else {}
    monkeypatch.setattr(config, 'provider_env', provider_env)
    monkeypatch.setattr(omniroute, 'prepare_launch', lambda model, p, ctx_bytes=0: ({}, None))
    monkeypatch.setattr('subprocess.call', lambda args, **k: plan_run['launched'].append(args) or 0)
    res = plan_execute.run(_project(tmp_path), str(tmp_path / 'pf'), 'p')
    assert res is True
    assert asked and asked[0]
    assert plan_run['launched'], 'exec session was not launched'
    assert '--model' in plan_run['launched'][0]
    assert plan_run['launched'][0][plan_run['launched'][0].index('--model') + 1] == omniroute.AUTO_MODEL


def test_failed_exec_launch_is_reported_as_not_launched(plan_run, monkeypatch, tmp_path):
    monkeypatch.setattr(config, 'active_provider', lambda s=None: {})
    monkeypatch.setattr(config, 'provider_env', lambda prof, model=None: {})

    def boom(args, **k):
        raise OSError('spawn refused')
    monkeypatch.setattr('subprocess.call', boom)
    res = plan_execute.run(_project(tmp_path), str(tmp_path / 'pf'), 'p')
    assert res is False
