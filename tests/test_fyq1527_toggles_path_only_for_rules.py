"""fyq1527 (Qwen T-2742 F1): the Memory tab posts the current folder with every
toggle, so the known-project check must guard only the write that uses it (the
rules flag). A budget or hook change for a folder outside the project list was
refused with a 400."""
import pytest

from claude_sessions import config, gui_api, hooks, memhub


@pytest.fixture()
def settings(monkeypatch):
    store = {'settings': {}}
    monkeypatch.setattr(config, 'load_settings', lambda: store['settings'])
    monkeypatch.setattr(config, 'save_settings', lambda s: store.update(settings=s))
    monkeypatch.setattr(hooks, 'across_accounts', lambda fn: True)
    return store


def test_a_budget_change_from_an_unlisted_folder_is_saved(settings, tmp_path):
    out = gui_api.call(gui_api.api_memory_toggles, {},
                       {'budget': 900, 'path': str(tmp_path / 'not-a-project')})
    assert out['ok'] is True
    assert settings['settings']['memory_budget'] == 900


def test_a_hook_change_from_an_unlisted_folder_is_saved(settings, monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(memhub, 'set_prompt_hook', lambda enc, on: calls.append(on))
    gui_api.call(gui_api.api_memory_toggles, {},
                 {'hook': False, 'enc': 'e', 'path': str(tmp_path / 'not-a-project')})
    assert calls == [False]


def test_the_rules_flag_still_refuses_an_unlisted_folder(settings, monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(memhub, 'set_memory_rules', lambda *a: calls.append(a))
    with pytest.raises(gui_api.BadRequest):
        gui_api.call(gui_api.api_memory_toggles, {},
                     {'rules': False, 'budget': 5, 'path': str(tmp_path / 'not-a-project')})
    assert calls == [] and 'memory_budget' not in settings['settings']
