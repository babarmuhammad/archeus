"""T-1643: claude_sessions/plan_execute.py:181-297 _plan and _headless at ff69adf0.

Selected candidates, not measured coverage. Closest existing tests:
tests/test_plan_execute.py fakes gui_api._run_cancellable for _plan and asserts
--model and --effort are present, and the blank-model case has no --model. None
asserts the exact argv, the no-exe paths, cfgdir, the save and cancel branches,
or the gateway path. tests/test_failover.py:428 fakes _run_cancellable for
_headless without a cancel. Nothing tests JobCancelled through _headless.
"""

import pytest

from claude_sessions import config, gateway, gui_api, memory, plan_execute, ui
from claude_sessions.gui_api import JobCancelled

DT = plan_execute._llmcall.DISALLOWED_TOOLS
BUDGET = ['--max-budget-usd', '1']


@pytest.fixture
def seams(monkeypatch, tmp_path):
    rec = {'run': [], 'cancellable': [], 'saved': [], 'ensure': [], 'pst': []}
    monkeypatch.setattr(config, 'get_claude_exe', lambda: 'C:/fake/claude.exe')
    monkeypatch.setattr(memory, '_budget_args', lambda: list(BUDGET))
    monkeypatch.setattr(plan_execute, '_plan_timeout', lambda: 123)
    monkeypatch.setattr(plan_execute, 'plan_store_path', lambda: str(tmp_path / 'plan.json'))
    monkeypatch.setattr(plan_execute, 'save_plan', lambda text, path: rec['saved'].append((text, path)))
    monkeypatch.setattr(config, 'active_provider', lambda: {})
    monkeypatch.setattr(config, 'provider_upstream', lambda prof: None)
    monkeypatch.setattr(gateway, 'ensure_running', lambda prof: rec['ensure'].append(prof))

    def run_progress(args, prompt, label, msg, timeout=None, cwd=None, env=None):
        rec['run'].append({'args': args, 'env': env})
        return rec.get('run_out', ('1. step', False))
    monkeypatch.setattr(ui, 'run_with_progress_stdin', run_progress)

    def run_cancellable(args, **kw):
        rec['cancellable'].append({'args': args, **kw})
        return rec.get('cancellable_out', 'plan text')
    monkeypatch.setattr(gui_api, '_run_cancellable', run_cancellable)
    return rec


def test_plan_without_exe_returns_empty(seams, monkeypatch):
    monkeypatch.setattr(config, 'get_claude_exe', lambda: None)
    assert plan_execute._plan('task', 'claude-opus-5', '/w') == ''
    assert seams['run'] == [] and seams['saved'] == []


def test_plan_argv_optional_flags(seams, monkeypatch):
    plan_execute._plan('task', 'claude-opus-5', '/w', effort='xhigh')
    assert seams['run'][-1]['args'] == [
        'C:/fake/claude.exe', '-p', '--disallowedTools', DT,
        '--model', 'claude-opus-5', '--effort', 'xhigh'] + BUDGET
    plan_execute._plan('task', '', '/w')
    assert seams['run'][-1]['args'] == [
        'C:/fake/claude.exe', '-p', '--disallowedTools', DT] + BUDGET


def test_plan_cfgdir_sets_env_only_when_given(seams):
    plan_execute._plan('task', 'm', '/w', cfgdir='/accounts/two')
    env = seams['run'][-1]['env']
    assert env['CLAUDE_CONFIG_DIR'] == '/accounts/two'
    plan_execute._plan('task', 'm', '/w')
    assert seams['run'][-1]['env'] is None


def test_plan_saves_only_nonempty_output(seams, monkeypatch):
    seams['run_out'] = ('   ', False)
    assert plan_execute._plan('task', 'm', '/w') == ''
    assert seams['saved'] == []
    seams['run_out'] = ('  1. step one  ', False)
    assert plan_execute._plan('task', 'm', '/w') == '1. step one'
    assert seams['saved'] == [('1. step one', plan_execute.plan_store_path())]


def test_plan_cancel_saves_nothing(seams):
    seams['run_out'] = (None, True)
    assert plan_execute._plan('task', 'm', '/w') == ''
    assert seams['saved'] == []


def test_headless_no_exe_and_env_merge(seams, monkeypatch):
    monkeypatch.setattr(config, 'get_claude_exe', lambda: None)
    assert plan_execute._headless('m', 'p', '/w') == ''
    assert seams['cancellable'] == []

    monkeypatch.setattr(config, 'get_claude_exe', lambda: 'C:/fake/claude.exe')
    out = plan_execute._headless('m', 'p', '/w', prov_env={'PV_TEST_KEY': 'v1'},
                                 cfgdir='/accounts/two')
    assert out == 'plan text'
    call = seams['cancellable'][-1]
    assert call['env']['PV_TEST_KEY'] == 'v1'
    assert call['env']['CLAUDE_CONFIG_DIR'] == '/accounts/two'
    assert call['args'][:4] == ['C:/fake/claude.exe', '-p', '--disallowedTools', DT]
    assert call['args'][4:6] == ['--model', 'm']


def test_headless_gateway_profile_starts_gateway_once(seams, monkeypatch):
    prof = {'gateway_kind': 'omni'}
    monkeypatch.setattr(config, 'provider_upstream', lambda p: 'http://upstream.test')
    plan_execute._headless('m', 'p', '/w', prov_env={'K': 'v'}, prof=prof)
    assert seams['ensure'] == [prof]
    assert seams['cancellable'][-1]['env']['ANTHROPIC_BASE_URL'] == 'http://upstream.test'

    seams['ensure'].clear()
    plan_execute._headless('m', 'p', '/w', prov_env={'K': 'v'}, prof={})
    assert seams['ensure'] == []


def test_headless_returns_stdout_with_plan_timeout(seams):
    seams['cancellable_out'] = 'plan text'
    assert plan_execute._headless('m', 'p', '/w') == 'plan text'
    assert seams['cancellable'][-1]['timeout'] == 123


@pytest.mark.xfail(strict=True, raises=pytest.fail.Exception, reason=(
    "plan_execute.py:295-296 _headless: 'except Exception: return \"\"' swallows "
    "gui_api.JobCancelled (gui_api.py:40, raised by _run_cancellable at "
    "gui_api.py:62 and 102 per its docstring at gui_api.py:54-55); ui.py:276-277 "
    "re-raises it for the same reason, so a cancelled council job keeps running"))
def test_headless_reraises_job_cancel(seams, monkeypatch):
    def cancelled(args, **kw):
        raise JobCancelled()
    monkeypatch.setattr(gui_api, '_run_cancellable', cancelled)
    with pytest.raises(JobCancelled):
        plan_execute._headless('m', 'p', '/w')
