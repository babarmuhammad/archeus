import pytest

from claude_sessions import gui_api
from claude_sessions import harnesses as _harnesses
from claude_sessions import skills


def test_skill_remove_accepts_a_managed_skill_under_a_capitalised_skills_parent(tmp_path, monkeypatch):
    root = tmp_path / 'synth-home'
    root.mkdir()
    monkeypatch.setattr(_harnesses, '_homes', lambda: [('synth', str(root))])
    monkeypatch.setattr(_harnesses, 'managed_dir_names', lambda: {'.agents'})
    skill = root / '.agents' / 'Skills' / 'my-skill'
    skill.mkdir(parents=True)
    (skill / 'SKILL.md').write_text('x', encoding='utf-8')
    deleted = []
    monkeypatch.setattr(skills, 'delete_skill', lambda d: deleted.append(d) or True)
    monkeypatch.setattr(skills, 'personal_accounts', lambda d: [])

    gui_api.api_skill_remove({}, {'dir': str(skill)})
    assert deleted == [str(skill)]
