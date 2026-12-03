"""Switch-account save (T-2440 F4, F5): the menu's re-read must not reset settings
and must not keep a login directory that changed while the menu was open."""
import json

import pytest

from claude_sessions import accounts, config, harnesses


@pytest.fixture
def switch(monkeypatch, tmp_path):
    settings_file = tmp_path / 'archeus.json'
    monkeypatch.setattr(config, 'settings_file', str(settings_file))
    saved = []
    monkeypatch.setattr(accounts, 'menu', lambda items, title: 'switch')
    monkeypatch.setattr(accounts, 'flash', lambda *a, **k: None)
    monkeypatch.setattr(config, 'save_settings', lambda st: saved.append(dict(st)) or True)

    def run(menu_snapshot, name, on_disk):
        if on_disk is not None:
            settings_file.write_text(on_disk, encoding='utf-8')
        accounts._account_actions(menu_snapshot, name, hid=harnesses.DEFAULT)
        return saved

    return run


def test_switch_keeps_settings_when_the_reread_fails(switch):
    # the file is corrupt at the instant of the pick: the reader hands back defaults, and
    # saving those would reset theme (T-2440 F4)
    saved = switch({'claude_config_dir': '', 'theme': 'zz-kept'}, '', '{"theme": "zz-kept"')
    assert saved and saved[0].get('theme') == 'zz-kept'


def test_switch_uses_the_login_dir_as_it_is_on_disk_now(switch, tmp_path):
    # another window re-pointed 'work' while the menu was open (T-2440 F5)
    menu_snap = {'accounts': [{'name': 'work', 'dir': str(tmp_path / 'old')}]}
    on_disk = json.dumps({'accounts': [{'name': 'work', 'dir': str(tmp_path / 'new')}],
                          'theme': 'zz-kept'})
    saved = switch(menu_snap, 'work', on_disk)
    assert saved and saved[0]['claude_config_dir'] == str(tmp_path / 'new')


def test_switch_refuses_a_login_removed_while_the_menu_was_open(switch, tmp_path):
    menu_snap = {'accounts': [{'name': 'work', 'dir': str(tmp_path / 'old')}]}
    saved = switch(menu_snap, 'work', json.dumps({'accounts': [], 'theme': 'zz-kept'}))
    assert saved == []
