"""T-1734: claude_sessions/plan_execute.py at branch pv20-fxh2 (tip of this worktree).

Ten probes, highest risk first. Each names the source branch it pins.

1  :339-342, :294-296  a cancel during the council critique fan-out propagates JobCancelled
2  :608-615            per-step review: a cancel between steps returns False, no launch, no plan file
3  :608-621            per-step review: every step declined returns False, no plan file, no launch
4  :632-635            write_plan_file failure returns False, no launch
5  :640-655            prepare_launch RuntimeError aborts before the exec launch
6  :378-379, :387-388  replan and replan_from_plan keep the stored plan when the model returns nothing
7  :55-58              check_endpoint treats an HTTP error status as a live endpoint, with a 5s timeout
8  :392-409            context_bytes counts CLAUDE.md and top-level rules/*.md only, plan weighted x3
9  :74-79              strict xfail: load_plan crashes with AttributeError on a JSON list
10 :77                 strict xfail: load_plan returns None, not '', for a null plan_text

Closest existing tests: tests/test_plan_execute.py (run() via harness keys,
council happy and failure paths, edit_plan, check_endpoint unreachable only),
tests/test_gaps20_plan_execute_a.py (_plan, _headless, JobCancelled through
_headless only), tests/test_gaps13_plan_execute_a.py (save_plan, load_plan
missing and invalid JSON). None pins the probes above.

Seams: tmp_path for every file, config and ui functions replaced, no subprocess,
no model call, no network.
"""

import os
import urllib.error
import urllib.request

import pytest

from claude_sessions import config, diffview, gui_api, memory, omniroute, plan_execute, render, sessions, ui
from claude_sessions.gui_api import JobCancelled

PLAN = '1. do the first step in detail\n2. verify the second step works as expected'


@pytest.fixture
def launch(monkeypatch, tmp_path):
    rec = {'plan_calls': 0, 'launched': [], 'flash': [], 'confirm': False, 'plan_out': PLAN,
           'cancel_seq': None}
    monkeypatch.setattr(config, 'get_claude_exe', lambda: 'C:/fake/claude.exe')
    monkeypatch.setattr(config, 'load_settings', lambda: {})
    monkeypatch.setattr(config, 'active_provider', lambda s=None: {})
    monkeypatch.setattr(config, 'provider_env', lambda prof, model=None: {})
    monkeypatch.setattr(config, 'all_config_dirs', lambda: [('default', str(tmp_path / 'acct'))])
    monkeypatch.setattr(sessions, 'load_add_dirs', lambda folder: [])
    monkeypatch.setattr(sessions, 'read_extra_paths', lambda folder: [])
    monkeypatch.setattr(ui, '_cls', lambda: None)
    monkeypatch.setattr(ui, 'menu', lambda items, title, **k: None)
    monkeypatch.setattr(ui, 'text_input', lambda prompt, default='': 'build it')
    monkeypatch.setattr(ui, 'confirm', lambda q, **k: rec['confirm'])
    monkeypatch.setattr(ui, 'flash', lambda msg, **k: rec['flash'].append(msg))
    monkeypatch.setattr(diffview, 'confirm', lambda old, new, title: True)
    monkeypatch.setattr(render, 'screen_restore', lambda: None)
    monkeypatch.setattr(render, 'screen_init', lambda: None)
    monkeypatch.setattr('subprocess.call', lambda args, **k: rec['launched'].append(args) or 0)

    def fake_plan(task, model, cwd, effort='', cfgdir=''):
        rec['plan_calls'] += 1
        return rec['plan_out']
    monkeypatch.setattr(plan_execute, '_plan', fake_plan)
    monkeypatch.setattr(plan_execute, 'PLAN_FILE', os.path.join('.archeus', 'plan-latest.md'))
    return rec


def _project(tmp_path):
    proj = tmp_path / 'proj'
    proj.mkdir()
    return str(proj)


def _cancel_on(n):
    calls = {'n': 0}

    def should_cancel():
        calls['n'] += 1
        return calls['n'] >= n
    return should_cancel


def test_council_cancel_during_critique_propagates(monkeypatch, tmp_path):
    monkeypatch.setattr(memory, '_budget_args', lambda: [])
    monkeypatch.setattr(config, 'get_claude_exe', lambda: 'C:/fake/claude.exe')
    monkeypatch.setattr(plan_execute, '_plan_timeout', lambda: 1)
    seen = []

    def run_cancellable(args, **kw):
        seen.append(args)
        if len(seen) == 2:
            raise JobCancelled()
        return 'a critique'
    monkeypatch.setattr(gui_api, '_run_cancellable', run_cancellable)
    with pytest.raises(JobCancelled):
        plan_execute.optimize_plan_council('task', PLAN, str(tmp_path))
    assert len(seen) == 2


def test_per_step_cancel_between_steps_launches_nothing(launch, tmp_path):
    proj = _project(tmp_path)
    launch['confirm'] = True
    res = plan_execute.run(proj, str(tmp_path / 'pf'), 'p', plan=PLAN, per_step=True,
                           should_cancel=_cancel_on(3))
    assert res is False
    assert launch['launched'] == []
    assert not os.path.exists(os.path.join(proj, plan_execute.PLAN_FILE))
    assert 'Cancelled' in launch['flash']


def test_per_step_all_declined_writes_nothing(launch, tmp_path):
    proj = _project(tmp_path)
    launch['confirm'] = False
    res = plan_execute.run(proj, str(tmp_path / 'pf'), 'p', plan=PLAN, per_step=True)
    assert res is False
    assert launch['launched'] == []
    assert not os.path.exists(os.path.join(proj, plan_execute.PLAN_FILE))
    assert 'No steps approved' in launch['flash']


def test_plan_file_write_failure_aborts_launch(launch, tmp_path):
    blocker = tmp_path / 'not-a-dir'
    blocker.write_text('x', encoding='utf-8')
    res = plan_execute.run(str(blocker), str(tmp_path / 'pf'), 'p')
    assert res is False
    assert launch['launched'] == []
    assert 'Could not save plan' in launch['flash']


def test_prepare_launch_failure_aborts_before_exec(launch, monkeypatch, tmp_path):
    monkeypatch.setattr(config, 'provider_env', lambda prof, model=None: {'ANTHROPIC_BASE_URL': 'http://x'})

    def boom(model, prof, ctx_bytes=0):
        raise RuntimeError('backend down')
    monkeypatch.setattr(omniroute, 'prepare_launch', boom)
    proj = _project(tmp_path)
    res = plan_execute.run(proj, str(tmp_path / 'pf'), 'p')
    assert res is False
    assert launch['launched'] == []
    assert any('backend down' in m for m in launch['flash'])


def test_replan_keeps_stored_plan_when_model_returns_nothing(monkeypatch, tmp_path):
    saved = []
    monkeypatch.setattr(plan_execute, '_plan', lambda *a, **k: '')
    monkeypatch.setattr(plan_execute, 'save_plan', lambda text, path: saved.append(text))
    monkeypatch.setattr(config, 'load_settings', lambda: {})
    assert plan_execute.replan('task', 'feedback') == ''
    assert plan_execute.replan_from_plan(PLAN, 'feedback', 'claude-opus-5', str(tmp_path)) == ''
    assert saved == []


def test_check_endpoint_http_error_counts_as_alive(monkeypatch):
    from claude_sessions import netsafe
    monkeypatch.setattr(netsafe, 'install', lambda: None)
    calls = []

    def urlopen(url, timeout=None):
        calls.append((url, timeout))
        raise urllib.error.HTTPError(url, 401, 'unauthorized', None, None)
    monkeypatch.setattr(urllib.request, 'urlopen', urlopen)
    plan_execute.check_endpoint('http://127.0.0.1:9/')
    assert calls == [('http://127.0.0.1:9/v1/models', 5)]


def test_context_bytes_counts_claude_md_and_top_level_rules_only(tmp_path):
    proj = tmp_path / 'proj'
    rules = proj / '.claude' / 'rules'
    (rules / 'nested.md').mkdir(parents=True)
    (proj / 'CLAUDE.md').write_text('x' * 100, encoding='utf-8')
    (rules / 'a.md').write_text('y' * 50, encoding='utf-8')
    (rules / 'b.txt').write_text('z' * 999, encoding='utf-8')
    assert plan_execute.context_bytes(str(proj), 'abc') == 100 + 50 + 3 * 3
    assert plan_execute.context_bytes(str(proj), None) == 150


@pytest.mark.xfail(strict=True, reason="plan_execute.py:76-79 load_plan: AttributeError escapes on a JSON list, the except clause does not catch it")
def test_load_plan_list_json_returns_empty_string(tmp_path):
    p = tmp_path / 'last_plan.json'
    p.write_text('[1, 2]', encoding='utf-8')
    assert plan_execute.load_plan(str(p)) == ''


@pytest.mark.xfail(strict=True, reason="plan_execute.py:77 load_plan: d.get('plan_text', '') returns None for a null value, docstring promises str")
def test_load_plan_null_plan_text_returns_empty_string(tmp_path):
    p = tmp_path / 'last_plan.json'
    p.write_text('{"plan_text": null}', encoding='utf-8')
    assert plan_execute.load_plan(str(p)) == ''
