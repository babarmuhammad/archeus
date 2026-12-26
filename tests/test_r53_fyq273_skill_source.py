"""Round 53 (owner 401): skill install and read take a source only from a known
project's skill folders or an account's own skills directory."""

import os

import pytest

from claude_sessions import gui_api


@pytest.fixture
def layout(tmp_path, monkeypatch):
    proj = tmp_path / 'proj'
    home_skills = tmp_path / 'acct' / '.claude' / 'skills'
    monkeypatch.setattr(gui_api._harnesses, 'skill_roots',
                        lambda: [('acct', str(home_skills))])
    monkeypatch.setattr(gui_api._harnesses, 'project_skill_roots',
                        lambda p: [os.path.join(p, '.claude', 'skills')])
    monkeypatch.setattr(gui_api._store, 'all_projects',
                        lambda: [('mode', str(proj), 'enc', None)])
    return tmp_path, proj, home_skills


def _skill(d):
    d.mkdir(parents=True)
    (d / 'SKILL.md').write_text('---\nname: x\n---\nbody\n', encoding='utf-8')
    return str(d)


def test_skill_source_refuses_a_claude_folder_outside_the_known_roots(layout):
    tmp, _proj, _home = layout
    outside = _skill(tmp / 'elsewhere' / '.claude' / 'skills' / 'loot')
    assert gui_api._skill_source_ok(outside) is False


def test_skill_source_accepts_a_known_project_claude_skills_folder(layout):
    _tmp, proj, _home = layout
    inside = _skill(proj / '.claude' / 'skills' / 'mine')
    assert gui_api._skill_source_ok(inside) is True


def test_skill_source_accepts_an_account_skills_directory(layout):
    _tmp, _proj, home = layout
    assert gui_api._skill_source_ok(_skill(home / 'mine')) is True


def test_skill_install_refuses_an_outside_source_before_copying(layout):
    tmp, _proj, _home = layout
    outside = _skill(tmp / 'elsewhere' / '.claude' / 'skills' / 'loot')
    with pytest.raises(gui_api.BadRequest):
        gui_api.api_skill_install({}, {'dir': outside})


@pytest.fixture
def personal(tmp_path, monkeypatch):
    from claude_sessions import skills
    root = tmp_path / 'personal'
    monkeypatch.setattr(skills, 'personal_dir', lambda *a, **k: str(root))
    root.mkdir()
    _skill(root / 'demo')
    return root


def test_skill_create_refuses_an_existing_skill_without_overwrite(personal):
    with pytest.raises(gui_api.Conflict) as e:
        gui_api.api_skill_create({}, {'name': 'Demo', 'description': 'd'})
    assert e.value.body['exists'] is True
    assert 'demo' in e.value.body['error']
    assert (personal / 'demo' / 'SKILL.md').read_text(encoding='utf-8').startswith('---')


def test_skill_create_overwrites_when_overwrite_is_true(personal):
    r = gui_api.api_skill_create({}, {'name': 'Demo', 'description': 'new',
                                      'overwrite': True})
    assert r['ok'] is True
    assert 'new' in (personal / 'demo' / 'SKILL.md').read_text(encoding='utf-8')


def test_skill_ai_job_refuses_an_existing_skill_without_overwrite(personal):
    with pytest.raises(gui_api.Conflict):
        gui_api.api_job_start({}, {'kind': 'skill_ai', 'name': 'Demo',
                                   'description': 'x', 'scope': 'personal'})
