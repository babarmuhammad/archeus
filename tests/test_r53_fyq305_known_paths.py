"""Round 53 (Qwen T-9019.F1, T-9022.F1/F2, T-9024.F4/F6): request paths that reach
a spawn, an editor, a settings write, a status read or a worktree removal must be
a known project, a known repo or worktree, or a known home. Anything else is refused
before the sink runs."""

import os

import pytest

from claude_sessions import gui, gui_api, worktrees


@pytest.fixture
def known(tmp_path, monkeypatch):
    base = os.path.realpath(str(tmp_path))
    proj = os.path.join(base, 'proj')
    home = os.path.join(base, 'home')
    outside = os.path.join(base, 'elsewhere')
    for d in (proj, home, outside):
        os.makedirs(d)
    monkeypatch.setattr(gui_api._store, 'all_projects',
                        lambda: [('mode', proj, 'enc', None)])
    monkeypatch.setattr(gui_api._harnesses, '_homes',
                        lambda: [('claude', os.path.join(home, '.claude'))])
    monkeypatch.setattr(gui_api._c, '_USERPROFILE', home)
    return {'proj': proj, 'home': home, 'outside': outside}


def test_inject_launch_refuses_a_directory_outside_every_known_project(known):
    with pytest.raises(gui_api.BadRequest):
        gui_api.api_inject_launch({}, {'path': known['outside'], 'enc': 'x',
                                       'sid': 's', 'cfgdir': ''})


def test_plan_launch_refuses_a_path_outside_known_projects_before_writing(known, monkeypatch):
    from claude_sessions import plan_execute
    written = []
    monkeypatch.setattr(plan_execute, 'write_plan_file',
                        lambda *a, **k: written.append(a) or 'x')
    with pytest.raises(gui_api.BadRequest):
        gui_api.api_job_start({}, {'kind': 'plan_launch', 'path': known['outside'],
                                   'task': 't', 'plan_text': 'p'})
    assert written == []


def test_gui_launch_session_refuses_an_outside_directory_before_spawning(known, monkeypatch):
    from claude_sessions import main, proc
    spawned = []
    monkeypatch.setattr(main, 'build_launch_command',
                        lambda *a, **k: (['claude'], {}, 'folder'))
    monkeypatch.setattr(proc, 'spawn_terminal',
                        lambda *a, **k: spawned.append(a) or (None, ''))
    ok, err = gui.launch_session(known['outside'], 'enc', 'new', {})
    assert ok is False
    assert spawned == []


def test_open_editor_refuses_a_file_outside_known_projects_and_homes(known, monkeypatch):
    from claude_sessions import config
    opened = []
    monkeypatch.setattr(config, 'open_in_editor', lambda f: opened.append(f) or True)
    secret = os.path.join(known['outside'], 'notes.txt')
    open(secret, 'w', encoding='utf-8').close()
    with pytest.raises(gui_api.BadRequest):
        gui_api.api_open_editor({}, {'file': secret})
    assert opened == []


def test_open_editor_opens_a_file_inside_a_known_project(known, monkeypatch):
    from claude_sessions import config
    opened = []
    monkeypatch.setattr(config, 'open_in_editor', lambda f: opened.append(f) or True)
    inside = os.path.join(known['proj'], 'CLAUDE.md')
    open(inside, 'w', encoding='utf-8').close()
    assert gui_api.api_open_editor({}, {'file': inside}) == {'ok': True}
    assert opened == [os.path.abspath(inside)]


def test_workspace_status_refuses_a_path_outside_known_repos(known):
    with pytest.raises(gui_api.BadRequest):
        gui_api.api_workspace_status({'path': known['outside'], 'enc': 'x'}, {})


def test_worktree_remove_refuses_a_path_git_does_not_list(known, monkeypatch):
    calls = []
    monkeypatch.setattr(worktrees, 'dirty', lambda p: (0, ''))
    monkeypatch.setattr(worktrees, 'list_worktrees', lambda p: [
        {'path': known['proj'], 'main': True}])
    monkeypatch.setattr(worktrees, '_git', lambda args, cwd, **k: calls.append(args) or '')
    ok, msg = worktrees.remove(known['outside'])
    assert ok is False
    assert not any(a[:2] == ['worktree', 'remove'] for a in calls)


def test_worktree_remove_refuses_the_main_working_tree(known, monkeypatch):
    calls = []
    monkeypatch.setattr(worktrees, 'dirty', lambda p: (0, ''))
    monkeypatch.setattr(worktrees, 'list_worktrees', lambda p: [
        {'path': known['proj'], 'main': True}])
    monkeypatch.setattr(worktrees, '_git', lambda args, cwd, **k: calls.append(args) or '')
    assert worktrees.remove(known['proj'])[0] is False
    assert not any(a[:2] == ['worktree', 'remove'] for a in calls)


def test_worktree_remove_runs_for_a_listed_linked_worktree(known, monkeypatch):
    linked = os.path.join(known['outside'], 'wt')
    os.makedirs(linked)
    calls = []
    monkeypatch.setattr(worktrees, 'dirty', lambda p: (0, ''))
    monkeypatch.setattr(worktrees, 'list_worktrees', lambda p: [
        {'path': known['proj'], 'main': True},
        {'path': linked, 'main': False}])
    monkeypatch.setattr(worktrees, '_git', lambda args, cwd, **k: calls.append(args) or '')
    assert worktrees.remove(linked) == (True, 'Removed wt')
    assert ['worktree', 'remove', linked] in calls
