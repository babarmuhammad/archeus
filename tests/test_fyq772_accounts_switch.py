"""fyq772: a switch over an unreadable settings file moves the bytes aside before the menu copy is saved."""
import glob

import pytest

from claude_sessions import accounts, config, harnesses


@pytest.fixture
def switch(monkeypatch, tmp_path):
    home = tmp_path / 'home'
    home.mkdir()
    monkeypatch.setenv('ARCHEUS_HOME', str(home))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(home / 'claude'))
    settings_file = home / 'archeus.json'
    monkeypatch.setattr(config, 'settings_file', str(settings_file))
    saved = []
    monkeypatch.setattr(accounts, 'menu', lambda items, title: 'switch')
    monkeypatch.setattr(accounts, 'flash', lambda *a, **k: None)
    monkeypatch.setattr(config, 'save_settings', lambda st: saved.append(dict(st)) or True)
    return settings_file, saved


def test_unreadable_settings_bytes_survive_as_a_corrupt_copy(switch):
    settings_file, saved = switch
    settings_file.write_text('{"theme": "zz-kept"', encoding='utf-8')
    accounts._account_actions({'claude_config_dir': '', 'theme': 'zz-kept'}, '', hid=harnesses.DEFAULT)
    assert saved and saved[0].get('theme') == 'zz-kept'
    kept = glob.glob(str(settings_file) + '.corrupt-*')
    assert kept, 'the unreadable settings bytes were overwritten with no copy left'
    assert open(kept[0], encoding='utf-8').read() == '{"theme": "zz-kept"'
