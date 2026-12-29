import pytest

from claude_sessions import gui_api
from claude_sessions import harnesses as _harnesses
from claude_sessions import skills


def test_skill_remove_refuses_a_skill_folder_outside_any_skills_root(tmp_path, monkeypatch):
    root = tmp_path / 'synth-home'
    root.mkdir()
    monkeypatch.setattr(_harnesses, '_homes', lambda: [('synth', str(root))])
    monkeypatch.setattr(_harnesses, 'managed_dir_names', lambda: {'.agents'})
    stray = root / 'plugins' / 'marketplace' / 'vendored'
    stray.mkdir(parents=True)
    (stray / 'SKILL.md').write_text('x', encoding='utf-8')
    deleted = []
    monkeypatch.setattr(skills, 'delete_skill', lambda d: deleted.append(d) or True)
    monkeypatch.setattr(skills, 'personal_accounts', lambda d: [])

    with pytest.raises(gui_api.BadRequest):
        gui_api.api_skill_remove({}, {'dir': str(stray)})
    assert deleted == [] and (stray / 'SKILL.md').exists()
