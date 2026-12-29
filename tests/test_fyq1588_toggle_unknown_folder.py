"""pv20-fyq1588 row F12 (Qwen T-2770 review, gui_api.py api_memory_toggles).

A budget or hook toggle that names a folder outside the project list is still saved
(fyq1527 pin), but it must not answer a silent ok:true: the response carries a note that
the folder was ignored for this toggle. The rules write keeps its 400 (fyq1527 pin).
"""
import pytest

from claude_sessions import config, gui_api, hooks, memhub


@pytest.fixture()
def settings(monkeypatch):
    store = {'settings': {}}
    monkeypatch.setattr(config, 'load_settings', lambda: store['settings'])
    monkeypatch.setattr(config, 'save_settings', lambda s: store.update(settings=s))
    monkeypatch.setattr(hooks, 'across_accounts', lambda fn: True)
    return store


def test_f12_a_hook_toggle_from_an_unknown_folder_says_the_folder_was_ignored(
        settings, monkeypatch, tmp_path):
    monkeypatch.setattr(memhub, 'set_prompt_hook', lambda enc, on: None)
    out = gui_api.call(gui_api.api_memory_toggles, {},
                       {'hook': False, 'enc': 'e', 'path': str(tmp_path / 'not-a-project')})
    assert out['ok'] is True
    assert out.get('note'), out


def test_f12_a_known_or_absent_folder_gets_no_note(settings, monkeypatch, tmp_path):
    monkeypatch.setattr(memhub, 'set_prompt_hook', lambda enc, on: None)
    out = gui_api.call(gui_api.api_memory_toggles, {}, {'hook': False, 'enc': 'e'})
    assert not out.get('note')
