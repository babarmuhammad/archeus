"""Round 53 (triage T-9016 items 1-5, 8; T-9017 items 1 and 3): wire handlers
that take a path or a config dir from the request body must check it against
the known projects or the known homes, the same way their sibling handlers do.
Each refusal is a BadRequest and leaves nothing written, copied or spawned."""

import os

import pytest

from claude_sessions import gui, gui_api, skills


@pytest.fixture
def layout(tmp_path, monkeypatch):
    proj = tmp_path / 'proj'
    outside = tmp_path / 'outside'
    home = tmp_path / 'acct'
    for d in (proj, outside, home):
        d.mkdir()
    monkeypatch.setattr(gui_api._store, 'all_projects',
                        lambda: [('mode', str(proj), 'enc', None)])
    monkeypatch.setattr(gui_api._harnesses, '_homes',
                        lambda: [('acct', str(home))])
    return tmp_path, proj, outside, home


def _skill(d):
    d.mkdir(parents=True)
    (d / 'SKILL.md').write_text('---\nname: x\n---\nbody\n', encoding='utf-8')
    return str(d)


def test_claude_md_save_refuses_a_directory_outside_known_projects(layout):
    _tmp, _proj, outside, _home = layout
    with pytest.raises(gui_api.BadRequest):
        gui_api.api_claude_md_save({}, {'path': str(outside), 'enc': 'x', 'text': 'hi'})
    assert not (outside / 'CLAUDE.md').exists()


def test_claude_md_scaffold_refuses_a_directory_outside_known_projects(layout):
    _tmp, _proj, outside, _home = layout
    with pytest.raises(gui_api.BadRequest):
        gui_api.api_claude_md_scaffold({}, {'path': str(outside), 'enc': 'x'})
    assert not (outside / 'CLAUDE.md').exists()


def test_skills_library_refuses_a_skill_folder_outside_the_sources(layout, monkeypatch):
    tmp, _proj, _outside, _home = layout
    copied = []
    monkeypatch.setattr(skills, 'install_personal', lambda d: copied.append(d) or [])
    src = _skill(tmp / 'elsewhere' / '.claude' / 'skills' / 'loot')
    with pytest.raises(gui_api.BadRequest):
        gui_api.api_skills_library({}, {'dir': src})
    assert copied == []


def test_skill_remove_refuses_a_claude_folder_under_an_unknown_root(layout, monkeypatch):
    tmp, _proj, _outside, _home = layout
    removed = []
    monkeypatch.setattr(skills, 'delete_skill', lambda d: removed.append(d) or True)
    monkeypatch.setattr(skills, 'personal_accounts', lambda d: [])
    target = _skill(tmp / 'notes' / '.claude' / 'x')
    with pytest.raises(gui_api.BadRequest):
        gui_api.api_skill_remove({}, {'dir': target})
    assert removed == []
    assert os.path.isfile(os.path.join(target, 'SKILL.md'))


def test_skill_remove_still_takes_a_skill_inside_a_known_project(layout, monkeypatch):
    _tmp, proj, _outside, _home = layout
    removed = []
    monkeypatch.setattr(skills, 'delete_skill', lambda d: removed.append(d) or True)
    monkeypatch.setattr(skills, 'personal_accounts', lambda d: [])
    target = _skill(proj / '.claude' / 'skills' / 'mine')
    gui_api.api_skill_remove({}, {'dir': target})
    assert removed == [target]


def test_agent_create_refuses_a_project_directory_outside_known_projects(layout):
    _tmp, _proj, outside, _home = layout
    with pytest.raises(gui_api.BadRequest):
        gui_api.api_agent_create({}, {'name': 'Reviewer', 'scope': 'project',
                                      'path': str(outside)})
    assert not (outside / '.claude').exists()


def test_loop_md_set_refuses_a_project_directory_outside_known_projects(layout):
    _tmp, _proj, outside, _home = layout
    with pytest.raises(gui_api.BadRequest):
        gui_api.api_loop_md_set({}, {'scope': 'project', 'path': str(outside),
                                     'text': 'do the thing'})
    assert not (outside / '.claude' / 'loop.md').exists()


def test_loop_ai_job_refuses_a_path_outside_known_projects(layout, monkeypatch):
    _tmp, _proj, outside, _home = layout
    started = []
    monkeypatch.setattr(gui_api, 'start_job', lambda *a, **k: started.append(a) or 'j')
    with pytest.raises(gui_api.BadRequest):
        gui_api.api_job_start({}, {'kind': 'loop_ai', 'scope': 'user',
                                   'path': str(outside), 'description': 'x'})
    assert started == []


@pytest.mark.parametrize('kind', ['ai_scaffold', 'memory_build', 'rules_sync'])
def test_job_start_refuses_a_project_kind_path_outside_known_projects(layout, monkeypatch, kind):
    _tmp, _proj, outside, _home = layout
    started = []
    monkeypatch.setattr(gui_api, 'start_job', lambda *a, **k: started.append(a) or 'j')
    with pytest.raises(gui_api.BadRequest):
        gui_api.api_job_start({}, {'kind': kind, 'path': str(outside)})
    assert started == []


def test_accounts_terminal_ignores_a_config_dir_that_is_not_a_known_home(layout, monkeypatch):
    _tmp, _proj, outside, _home = layout
    seen = {}
    monkeypatch.setattr(gui_api._harnesses, 'login_argv', lambda hid: ['cli'])
    monkeypatch.setattr(gui_api._proc, 'spawn_terminal',
                        lambda argv, env=None, title=None: seen.update(env=env) or (1, ''))
    gui_api.api_accounts_terminal({}, {'dir': str(outside), 'hid': 'claude'})
    assert str(outside) not in ' '.join(str(v) for v in seen['env'].values())


def test_launch_refuses_a_config_dir_that_is_not_a_known_home(layout, monkeypatch):
    _tmp, _proj, outside, _home = layout
    called = []
    monkeypatch.setattr(gui, 'launch_session',
                        lambda *a, **k: called.append(a) or (True, ''))
    with pytest.raises(gui_api.BadRequest):
        gui._api_launch({}, {'path': '', 'enc': '', 'choice': 'new',
                             'opts': {'cfgdir': str(outside)}})
    assert called == []


def test_launch_refuses_a_permission_mode_outside_the_curated_list(layout, monkeypatch):
    _tmp, proj, _outside, _home = layout
    spawned = []
    monkeypatch.setattr('claude_sessions.proc.spawn_terminal',
                        lambda *a, **k: spawned.append(a) or (None, ''))
    with pytest.raises(gui_api.BadRequest, match='not a Claude Code value'):
        gui._api_launch({}, {'path': str(proj), 'enc': '', 'choice': 'new',
                             'opts': {'perm': '--dangerously-skip'}})
    assert spawned == []


def test_launch_accepts_a_codex_permission_mode_for_a_codex_home(layout, monkeypatch):
    _tmp, _proj, _outside, home = layout
    monkeypatch.setattr(gui_api._harnesses, '_homes', lambda: [('codex', str(home))])
    called = []
    monkeypatch.setattr(gui, 'launch_session',
                        lambda *a, **k: called.append(a) or (True, ''))
    got = gui._api_launch({}, {'path': '', 'enc': '', 'choice': 'new',
                               'opts': {'cfgdir': str(home), 'perm': 'never'}})
    assert got == {'ok': True, 'error': ''}
    assert len(called) == 1


def test_launch_refuses_an_effort_outside_the_curated_list(layout, monkeypatch):
    _tmp, proj, _outside, _home = layout
    spawned = []
    monkeypatch.setattr('claude_sessions.proc.spawn_terminal',
                        lambda *a, **k: spawned.append(a) or (None, ''))
    with pytest.raises(gui_api.BadRequest, match='not a Claude Code value'):
        gui._api_launch({}, {'path': str(proj), 'enc': '', 'choice': 'new',
                             'opts': {'effort': 'extreme'}})
    assert spawned == []
