"""Rename and remove must save settings read after the menu (T-2440 F1)."""

import pytest

from claude_sessions import accounts, config, harnesses


@pytest.mark.xfail(strict=True, reason='OWNER (T-2440 F1): rename/remove save the dict read before the menu. '
                                       'Fix = reload before save, but tests/test_gaps3_claude_sessions_accounts.py '
                                       '(3 pins) assume the caller dict is what gets saved; owner must pick '
                                       'disk-as-truth and update those pins')
@pytest.mark.parametrize('action', ['rename', 'remove'])
def test_account_action_keeps_settings_saved_while_menu_open(monkeypatch, tmp_path, action):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude'))
    disk = {'claude_config_dir': '', 'accounts': [{'name': 'work', 'dir': str(tmp_path / 'w')}],
            'theme': 'dark'}

    def menu(items, title):
        # the GUI writes settings from a request thread while the menu is open
        disk['profile_saved_meanwhile'] = {'x': 1}
        return action

    monkeypatch.setattr(accounts, 'menu', menu)
    monkeypatch.setattr(accounts, 'text_input', lambda *a, **k: 'renamed')
    monkeypatch.setattr(accounts, 'flash', lambda *a, **k: None)
    monkeypatch.setattr(config, 'load_settings', lambda: {
        k: (list(v) if isinstance(v, list) else v) for k, v in disk.items()})
    def save(s):          # save_settings writes the whole dict back
        disk.clear()
        disk.update(s)
        return True

    monkeypatch.setattr(config, 'save_settings', save)

    # the in-memory dict the menu was opened from still names the old roster
    stale = {'claude_config_dir': '', 'accounts': [{'name': 'work', 'dir': str(tmp_path / 'w')}]}
    accounts._account_actions(stale, 'work', hid=harnesses.DEFAULT)

    assert disk.get('profile_saved_meanwhile') == {'x': 1}
    names = [a.get('name') for a in disk.get('accounts', [])]
    if action == 'rename':
        assert names == ['renamed']
    else:
        assert names == []
