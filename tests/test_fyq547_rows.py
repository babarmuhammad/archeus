import threading

import pytest

from claude_sessions import config, plan_execute, render, ui

PLAN = '1. do the first step in detail\n2. verify the second step works as expected'


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude-config'))
    from claude_sessions import gui_api  # noqa: F401 (installs the job bridge on ui)
    return tmp_path


def _off_thread(fn):
    out = {}
    t = threading.Thread(target=lambda: out.update(r=fn()), daemon=True)
    t.start()
    t.join(5)
    assert not t.is_alive(), 'a request thread blocked on the console'
    return out['r']


def test_text_input_off_a_job_thread_returns_default(home):
    assert _off_thread(lambda: ui.text_input('name?', default='dflt')) == 'dflt'


def test_ui_confirm_off_a_job_thread_refuses(home):
    assert _off_thread(lambda: ui.confirm('wipe it?', danger=True)) is False


def test_keyboard_interrupt_in_exec_still_reenters_the_tui_screen(home, monkeypatch):
    proj = home / 'proj'
    proj.mkdir()
    calls = []
    monkeypatch.setattr(config, 'load_settings', lambda: {})
    monkeypatch.setattr(config, 'active_provider', lambda s=None: {})
    monkeypatch.setattr(config, 'provider_env', lambda prof, model=None: {})
    monkeypatch.setattr(config, 'all_config_dirs', lambda: [('default', str(home / 'acct'))])
    monkeypatch.setattr(ui, '_cls', lambda: None)
    monkeypatch.setattr(ui, 'menu', lambda items, title, **k: '')
    monkeypatch.setattr(ui, 'text_input', lambda prompt, default='': 'build it')
    monkeypatch.setattr(ui, 'confirm', lambda q, **k: False)
    monkeypatch.setattr(ui, 'flash', lambda msg, **k: None)
    monkeypatch.setattr(plan_execute, 'write_plan_file', lambda pp, task, plan: str(home / 'plan.md'))
    monkeypatch.setattr(plan_execute, 'plan_review_loop', lambda plan, title='': plan)
    monkeypatch.setattr(plan_execute, 'build_exec_launch', lambda *a, **k: (['claude.exe'], {}))
    monkeypatch.setattr(render, 'screen_restore', lambda: calls.append('restore'))
    monkeypatch.setattr(render, 'screen_init', lambda: calls.append('init'))

    def interrupted(args, **k):
        raise KeyboardInterrupt
    monkeypatch.setattr('subprocess.call', interrupted)

    with pytest.raises(KeyboardInterrupt):
        plan_execute.run(str(proj), str(home / 'folder'), 'proj', plan=PLAN)
    assert calls == ['restore', 'init']


def test_project_board_keeps_each_repos_unknown_overlap_list(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    from claude_sessions import connections, repos, worktrees
    repo = tmp_path / 'repo'
    repo.mkdir()
    monkeypatch.setattr(repos, 'remember', lambda entries: None)
    monkeypatch.setattr(connections, '_discover_repos', lambda root, proj: [str(repo)])
    monkeypatch.setattr(worktrees, '_sessions_by_cwd', lambda root, proj: {})
    monkeypatch.setattr(worktrees, 'board', lambda path, proj, by_cwd=None: {
        'worktrees': [{'path': str(repo), 'main': True}], 'overlaps_unknown': ['wt-x']})
    out = worktrees.project_board(str(tmp_path))
    assert out['repos'][0]['overlaps_unknown'] == ['wt-x']
