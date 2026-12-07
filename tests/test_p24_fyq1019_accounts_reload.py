"""fyq1019 OWNER pin (T-2538 F7): rename/remove after the menu opened, with the settings file gone.

Strict xfail: the current reload (accounts._reloaded) keeps the menu's copy when the file is absent,
and test_fyq659_account_rename_remove and test_gaps3_claude_sessions_accounts pin that. So a save
after the file was deleted writes the menu's copy back (resurrects the file). Recommendation: when the
file is absent, take load_settings() as the switch arm does, and update those two pins with it.
"""
import json

import pytest

from claude_sessions import accounts, config, harnesses


@pytest.mark.xfail(strict=True, reason='OWNER: _reloaded keeps the menu copy when settings.json is gone, '
                   'so the save resurrects it (pinned by test_fyq659 and test_gaps3 accounts)')
def test_remove_does_not_resurrect_a_settings_file_deleted_while_the_menu_was_open(monkeypatch, tmp_path):
    saved = []
    monkeypatch.setattr(config, 'settings_file', str(tmp_path / 'archeus.json'))
    monkeypatch.setattr(config, 'save_settings', lambda s: saved.append(json.loads(json.dumps(s))) or True)
    monkeypatch.setattr(accounts, 'flash', lambda *a, **k: None)
    monkeypatch.setattr(accounts, 'menu', lambda items, title: 'remove')
    menu_copy = {'claude_config_dir': '', 'accounts': [{'name': 'work', 'dir': '/w'}], 'theme': 'light'}
    accounts._account_actions(menu_copy, 'work', hid=harnesses.DEFAULT)
    assert saved == []
