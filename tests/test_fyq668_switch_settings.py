"""Switch-account re-read (CODEX-REVIEW delta50, claude_sessions/accounts.py switch arm).

(a) the settings file was cleared to a valid `{}` while the menu was open: the
    menu's stale copy must not be saved back (it would resurrect cleared settings).
(b) the settings file became malformed while the menu was open: the stale copy
    must not overwrite it. Pinned the other way by test_fyq661 until that test changes.
"""
import json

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
    flashes = []
    monkeypatch.setattr(accounts, 'menu', lambda items, title: 'switch')
    monkeypatch.setattr(accounts, 'flash', lambda msg, **k: flashes.append(msg))
    monkeypatch.setattr(config, 'save_settings', lambda st: saved.append(dict(st)) or True)

    def run(menu_snapshot, name, on_disk):
        settings_file.write_text(on_disk, encoding='utf-8')
        accounts._account_actions(menu_snapshot, name, hid=harnesses.DEFAULT)
        return saved, flashes

    return run


def test_cleared_settings_are_not_resurrected_by_the_stale_menu_copy(switch, tmp_path):
    # the user cleared the settings to {} during the menu: the stale copy with the
    # 'work' login and a theme must not be written back
    menu_snap = {'accounts': [{'name': 'work', 'dir': str(tmp_path / 'w')}], 'theme': 'zz-stale'}
    saved, _ = switch(menu_snap, 'work', '{}')
    assert saved == [], 'a valid {} on disk was overwritten with the stale menu copy'


def test_cleared_settings_default_login_takes_disk_theme_not_stale(switch):
    saved, _ = switch({'claude_config_dir': '', 'theme': 'zz-stale'}, 'default', '{}')
    assert saved and saved[0].get('theme') != 'zz-stale', 'stale theme resurrected from the menu copy'


@pytest.mark.xfail(strict=True, reason='pinned by test_fyq661_accounts_switch.py::'
                   'test_switch_keeps_settings_when_the_reread_fails; that test must change '
                   'to assert refusal before this passes')
def test_malformed_settings_are_not_overwritten_by_the_stale_menu_copy(switch):
    saved, flashes = switch({'claude_config_dir': '', 'theme': 'zz-stale'}, '', '{"theme": "zz-kept"')
    assert saved == [], 'a malformed settings file was overwritten'
    assert flashes and not flashes[-1].startswith('Active account'), 'no error shown after a malformed read'
