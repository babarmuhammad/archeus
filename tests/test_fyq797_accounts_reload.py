"""Rename and remove save what is on disk now, not the dict the menu opened with (T-2440 F1)."""
import json

from claude_sessions import accounts, config, harnesses


def _setup(monkeypatch, tmp_path, on_disk):
    path = tmp_path / 'archeus.json'
    path.write_text(json.dumps(on_disk), encoding='utf-8')
    saved = []
    monkeypatch.setattr(config, 'settings_file', str(path))
    monkeypatch.setattr(config, 'save_settings', lambda s: saved.append(json.loads(json.dumps(s))) or True)
    monkeypatch.setattr(accounts, 'flash', lambda *a, **k: None)
    return saved


def _menu_pick(monkeypatch, act):
    monkeypatch.setattr(accounts, 'menu', lambda items, title: act)


def test_remove_keeps_settings_written_while_the_menu_was_open(monkeypatch, tmp_path):
    menu_copy = {'claude_config_dir': '', 'accounts': [{'name': 'work', 'dir': '/w'}], 'theme': 'light'}
    on_disk = {'claude_config_dir': '', 'accounts': [{'name': 'work', 'dir': '/w'}], 'theme': 'dark'}
    saved = _setup(monkeypatch, tmp_path, on_disk)
    _menu_pick(monkeypatch, 'remove')
    accounts._account_actions(menu_copy, 'work', hid=harnesses.DEFAULT)
    assert saved and saved[0]['theme'] == 'dark'
    assert saved[0]['accounts'] == []


def test_rename_keeps_settings_written_while_the_prompt_was_open(monkeypatch, tmp_path):
    menu_copy = {'claude_config_dir': '', 'accounts': [{'name': 'work', 'dir': '/w'}], 'theme': 'light'}
    on_disk = {'claude_config_dir': '', 'accounts': [{'name': 'work', 'dir': '/w'}], 'theme': 'dark'}
    saved = _setup(monkeypatch, tmp_path, on_disk)
    _menu_pick(monkeypatch, 'rename')
    monkeypatch.setattr(accounts, 'text_input', lambda *a, **k: 'job')
    accounts._account_actions(menu_copy, 'work', hid=harnesses.DEFAULT)
    assert saved and saved[0]['theme'] == 'dark'
    assert saved[0]['accounts'] == [{'name': 'job', 'dir': '/w'}]


def test_remove_of_a_login_deleted_meanwhile_saves_nothing(monkeypatch, tmp_path):
    menu_copy = {'claude_config_dir': '', 'accounts': [{'name': 'work', 'dir': '/w'}]}
    on_disk = {'claude_config_dir': '', 'accounts': [], 'theme': 'dark'}
    saved = _setup(monkeypatch, tmp_path, on_disk)
    _menu_pick(monkeypatch, 'remove')
    accounts._account_actions(menu_copy, 'work', hid=harnesses.DEFAULT)
    assert saved == []


def test_remove_finds_a_login_whose_name_is_shared_by_keying_on_its_dir(monkeypatch, tmp_path):
    rows = [{'name': 'work', 'dir': '/w1'}, {'name': 'work', 'dir': '/w2'}]
    menu_copy = {'claude_config_dir': '', 'accounts': list(rows)}
    saved = _setup(monkeypatch, tmp_path, {'claude_config_dir': '', 'accounts': list(rows)})
    _menu_pick(monkeypatch, 'remove')
    accounts._account_actions(menu_copy, '/w2', hid=harnesses.DEFAULT)
    assert saved and saved[0]['accounts'] == [{'name': 'work', 'dir': '/w1'}]
