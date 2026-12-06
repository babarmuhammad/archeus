import pytest

from claude_sessions import config, gui_api, memhub


def test_a_memory_hook_the_settings_did_not_keep_is_an_error_not_ok(monkeypatch):
    saved = []
    monkeypatch.setattr(config, 'load_settings', lambda: {})
    monkeypatch.setattr(config, 'save_settings', lambda s: saved.append(s))
    monkeypatch.setattr(memhub, 'set_prompt_hook', lambda enc, on: False)
    with pytest.raises(gui_api.BadRequest, match='settings.json could not be saved'):
        gui_api.api_memory_toggles({}, {'enc': 'proj-1', 'hook': True})
