import json

import pytest

from claude_sessions import config, gui_api, hooks


@pytest.fixture
def three(tmp_path, monkeypatch):
    accounts = []
    for name in ('one', 'two', 'three'):
        (tmp_path / name).mkdir()
        (tmp_path / name / 'settings.json').write_text(json.dumps(
            {'hooks': {'Stop': [{'hooks': [{'type': 'command', 'command': 'ruff ConvertFrom-Json'}]}]}}),
            encoding='utf-8')
        accounts.append((name, str(tmp_path / name)))
    monkeypatch.setattr(hooks, 'account_dirs', lambda: accounts)
    real = hooks._save
    monkeypatch.setattr(hooks, '_save', lambda d, cfgdir=None: False if cfgdir == accounts[1][1] else real(d, cfgdir))
    return lambda: [json.loads((tmp_path / n / 'settings.json').read_text(encoding='utf-8')).get('hooks')
                    for n, _d in accounts]


def test_an_install_goes_on_past_an_account_that_refuses(three):
    key = 'log-failed-turns'
    r = gui_api.api_hooks_template({}, {'key': key})
    assert (r['ok'], r['accounts']) == (False, ['one', 'three'])
    assert r['error'] == 'settings.json save failed for two; saved for one, three'
    assert ['StopFailure' in h for h in three()] == [True, False, True]


def test_a_purge_goes_on_past_an_account_that_refuses_and_counts_what_went(three):
    r = gui_api.api_hooks_purge({}, {})
    assert r == {'ok': False, 'removed': 2, 'error': 'settings.json save failed for two; saved for one, three'}
    assert ['Stop' in (h or {}) for h in three()] == [False, True, False]


def test_a_hook_added_to_some_accounts_keeps_the_name_it_was_given(three, tmp_path, monkeypatch):
    monkeypatch.setattr(config, 'settings_file', str(tmp_path / 'archeus.json'))
    ok, why = hooks.add_hook('PreToolUse', 'mine.cmd', name='My check')
    assert (ok, why) == (False, 'settings.json save failed for two; saved for one, three')
    assert hooks.label_of('PreToolUse', hooks._cmd_keys({'hooks': [{'type': 'command', 'command': 'mine.cmd'}]}))['name'] == 'My check'
