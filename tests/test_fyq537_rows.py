"""Rows fyq537 (Qwen T-2412 rows 1-7 and 12): job cap order, system prompt save
result, failover liveness, known-path checks on worktrees and ctxaudit compact,
worktree merge preview, and agentnudge names that sanitise to nothing."""

import os
import subprocess
import threading
import time
from pathlib import Path

import pytest

from claude_sessions import agentnudge_hook, gui_api, proxy_base
from claude_sessions import config as _config
from claude_sessions import failover as fov
from harness import Sandbox

APP_JS = Path(__file__).resolve().parent.parent / 'claude_sessions' / 'web' / 'app.js'


@pytest.fixture
def project(tmp_path, monkeypatch):
    Sandbox(monkeypatch, tmp_path)
    proj = tmp_path / 'proj'
    outside = tmp_path / 'outside'
    for d in (proj, outside):
        d.mkdir()
    monkeypatch.setattr(gui_api._store, 'all_projects',
                        lambda: [('mode', str(proj), 'enc', None)])
    return proj, outside


# ── row 1: job cap ───────────────────────────────────────────────

def test_job_cap_ignores_stuck_jobs_that_the_reaper_would_clear(tmp_path, monkeypatch):
    Sandbox(monkeypatch, tmp_path)
    old = time.time() - gui_api._STUCK_AFTER - 60
    stuck = {'s%d' % i: {'id': 's%d' % i, 'status': 'running', 'started': old,
                         'beat': None, 'label': 'x'}
             for i in range(gui_api._MAX_RUNNING_JOBS)}
    monkeypatch.setattr(gui_api, '_JOBS', stuck)
    assert gui_api.start_job('fresh', lambda: None)


# ── row 2: system prompt save reports failure ────────────────────

def test_system_prompt_set_reports_failed_write(tmp_path, monkeypatch):
    Sandbox(monkeypatch, tmp_path)
    monkeypatch.setattr(gui_api, '_folder', lambda cfgdir, enc: str(tmp_path))
    monkeypatch.setattr(gui_api._c, 'write_atomic', lambda p, t, mode=None: False)
    r = gui_api.api_system_prompt_set({}, {'enc': 'x', 'text': 'hello'})
    assert r['ok'] is False and r.get('error')


def test_spsave_checks_the_response_before_toasting_saved():
    src = APP_JS.read_text(encoding='utf-8')
    body = src[src.index('async function spSave('):src.index("System prompt saved") + 40]
    assert 'r.ok' in body
    assert body.index('r.ok') < body.index("System prompt saved")


# ── rows 3 and 4: failover liveness ──────────────────────────────

def _lock(profile_id, data):
    d = fov._daemon({'id': profile_id})
    os.makedirs(os.path.dirname(d.lock_path()), exist_ok=True)
    import json
    with open(d.lock_path(), 'w', encoding='utf-8') as f:
        json.dump(data, f)


@pytest.fixture
def failover_profile(tmp_path, monkeypatch):
    Sandbox(monkeypatch, tmp_path)
    monkeypatch.setattr(_config, 'active_provider', lambda s=None: {'id': 'p1'})
    return 'p1'


def test_failover_running_true_for_live_owned_lock(failover_profile):
    _lock(failover_profile, {'pid': os.getpid(), 'port': 9, 'ctime': proxy_base._own_ctime()})
    assert gui_api._failover_running() == (True, 9)


def test_failover_running_false_for_spawn_claim(failover_profile):
    _lock(failover_profile, {'pid': os.getpid(), 'port': 9, 'claim': True,
                             'started': time.time()})
    assert gui_api._failover_running()[0] is False


def test_failover_running_false_when_pid_was_reused(failover_profile):
    _lock(failover_profile, {'pid': os.getpid(), 'port': 9, 'ctime': 1.0})
    assert gui_api._failover_running()[0] is False


# ── row 5: worktrees board needs a known project ─────────────────

def test_worktrees_refuses_a_path_outside_known_projects(project, monkeypatch):
    _proj, outside = project
    from claude_sessions import worktrees
    seen = []
    monkeypatch.setattr(worktrees, 'project_board', lambda *a, **k: seen.append(a) or {})
    with pytest.raises(gui_api.BadRequest):
        gui_api.api_worktrees({'path': str(outside)}, None)
    assert seen == []


# ── row 6: ctxaudit compact needs a known project ────────────────

def test_ctxaudit_compact_refuses_a_path_outside_known_projects(project):
    _proj, outside = project
    md = outside / 'CLAUDE.md'
    md.write_text('# notes\n', encoding='utf-8')
    with pytest.raises(gui_api.BadRequest):
        gui_api.api_ctxaudit_compact({}, {'path': str(outside)})
    assert md.read_text(encoding='utf-8') == '# notes\n'


# ── row 7: merge gate previews the branch, not the target tree ───

def _git(cwd, *args):
    subprocess.run(['git', '-c', 'user.email=t@t', '-c', 'user.name=t', *args],
                   cwd=cwd, check=True, capture_output=True)


def test_merge_gate_previews_the_branch_diff(project, monkeypatch):
    proj, _outside = project
    _git(proj, 'init', '-q', '-b', 'main')
    (proj / 'base.txt').write_text('base\n', encoding='utf-8')
    _git(proj, 'add', '.')
    _git(proj, 'commit', '-q', '-m', 'base')
    _git(proj, 'checkout', '-q', '-b', 'feat')
    (proj / 'branch_only.txt').write_text('from branch\n', encoding='utf-8')
    _git(proj, 'add', '.')
    _git(proj, 'commit', '-q', '-m', 'branch change')
    _git(proj, 'checkout', '-q', 'main')
    (proj / 'target_dirty.txt').write_text('uncommitted on main\n', encoding='utf-8')

    from claude_sessions import diffview
    shown = []
    monkeypatch.setattr(diffview, 'confirm',
                        lambda old, new, title: shown.append(new) or False)
    jid = gui_api.api_job_start({}, {'kind': 'worktree_merge', 'path': str(proj),
                                     'branch': 'feat'})['job']
    deadline = time.time() + 30          # Sandbox makes time.sleep a no-op
    while gui_api._JOBS[jid]['status'] in ('running', 'awaiting') and time.time() < deadline:
        threading.Event().wait(0.05)
    assert shown, 'merge gate was not shown: %r' % gui_api._JOBS[jid]
    assert 'branch_only.txt' in shown[0]
    assert 'target_dirty.txt' not in shown[0]


# ── row 12: agentnudge name that sanitises to nothing ───────────

def test_agentnudge_skips_an_agent_whose_name_sanitises_to_empty():
    agents = [{'name': '!!!', 'keywords': ['parse', 'json', 'data']}]
    assert agentnudge_hook.suggest('parse the json data', agents) == []
