"""T-2056: hand-edited hook entries in claude_sessions/hooks.py, worktree pv20-fyh4.

`_entry_commands` iterated `entry.get('hooks')` without checking it was a list, so a
hand-edited `"hooks": 5` (or a string, or a dict) raised TypeError inside every
caller: the hooks listing, the purge in gui_api, and the fan-out move and remove.
The entry points that read a top-level `hooks` value, or an event value, that is
not an object or a list crashed the same way.

Strict xfails:
 X1. hooks.py `_entry_commands` keeps str() of a non-string command, so `{'command': 42}`
     still yields '42'. The premise "skipped" conflicts with
     tests/test_gaps3_claude_sessions_hooks_a.py:366 and
     tests/v1/unit/test_gaps27_cs_hooks_a.py:133, which both pin the str() behaviour.
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import pytest  # noqa: E402

from harness import Sandbox  # noqa: E402
from claude_sessions import events, hooks, jsonstore  # noqa: E402


@pytest.fixture
def acct(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    monkeypatch.setattr(events, 'record', lambda *a, **k: True)
    monkeypatch.setattr(jsonstore, 'unreadable', set())
    d = tmp_path / 'acct'
    d.mkdir()
    monkeypatch.setattr(hooks, 'account_dirs', lambda: [('acct', str(d))])
    return str(d)


def _raw(d):
    with open(os.path.join(d, 'settings.json'), 'rb') as f:
        return f.read()


def _seed(d, obj):
    with open(os.path.join(d, 'settings.json'), 'w', encoding='utf-8') as f:
        json.dump(obj, f, indent=2)


def _json(d):
    return json.loads(_raw(d).decode('utf-8-sig'))


def _menu_texts(monkeypatch):
    seen = []

    def fake(items, title=''):
        seen.append([text for text, _ in items])
        return None
    monkeypatch.setattr(hooks, 'menu', fake)
    return seen


MALFORMED_HOOKS = [5, 'junk', {'command': 'echo'}]
VALID = {'matcher': 'Bash', 'hooks': [{'type': 'command', 'command': 'echo ok-hook'}]}


@pytest.mark.parametrize('value', MALFORMED_HOOKS)
def test_a_non_list_hooks_value_yields_no_commands(value):
    assert hooks._entry_commands({'hooks': value}) == []
    assert hooks._cmd_keys({'hooks': value}) == []
    assert hooks.derived_label({'hooks': value}, 'Stop') == '(empty)'


@pytest.mark.parametrize('entry', ['junk', 7, None])
def test_a_non_dict_entry_yields_no_commands(entry):
    assert hooks._entry_commands(entry) == []


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: hooks.py _entry_commands str()s a non-string command, so 42 '
                          'yields "42"; the premise says it is skipped. Conflicts with '
                          'tests/test_gaps3_claude_sessions_hooks_a.py:366 and '
                          'tests/v1/unit/test_gaps27_cs_hooks_a.py:133, which pin the str() form')
def test_an_item_without_a_string_command_is_skipped():
    entry = {'hooks': [{'command': 42}, {'command': 'echo ok-hook'}, {}]}
    assert hooks._entry_commands(entry) == ['echo ok-hook']


@pytest.mark.parametrize('value', MALFORMED_HOOKS)
def test_the_listing_shows_a_valid_hook_beside_a_malformed_entry(acct, monkeypatch, value):
    _seed(acct, {'hooks': {'Stop': [{'hooks': value}, VALID]}})
    seen = _menu_texts(monkeypatch)
    hooks.hooks_menu(cfgdir=acct)
    assert any('echo ok-hook' in t for t in seen[0])


def test_purge_keeps_the_malformed_entry_and_the_user_keys(acct):
    from claude_sessions import gui_api
    broken = {'hooks': [{'type': 'command', 'command': 'prettier --write .'}]}
    malformed = {'hooks': 5}
    _seed(acct, {'hooks': {'Stop': [malformed, broken, {'hooks': 'junk', 'matcher': 'Bash'}]},
                 'permissions': {'allow': ['keep-me']}})
    out = gui_api.api_hooks_purge(None, {'cfgdir': acct})
    assert out == {'ok': True, 'removed': 1}
    data = _json(acct)
    assert data['hooks']['Stop'] == [malformed, {'hooks': 'junk', 'matcher': 'Bash'}]
    assert data['permissions'] == {'allow': ['keep-me']}


def _default_account(monkeypatch, *others):
    default = os.path.dirname(hooks.settings_path_for())
    monkeypatch.setattr(hooks, 'account_dirs',
                        lambda: [('default', default), *[(o, o) for o in others]])
    return default


def test_fan_out_remove_takes_the_valid_hook_and_keeps_the_malformed_entry(monkeypatch, acct):
    default = _default_account(monkeypatch)
    malformed = {'hooks': 5}
    _seed(default, {'hooks': {'Stop': [malformed, VALID]}, 'permissions': {'allow': ['keep']}})
    assert hooks.remove_hook('Stop', 1) is True
    data = _json(default)
    assert data['hooks'] == {'Stop': [malformed]}
    assert data['permissions'] == {'allow': ['keep']}


def test_fan_out_remove_of_a_malformed_entry_spares_a_different_malformed_one(monkeypatch, tmp_path):
    other = tmp_path / 'other'
    other.mkdir()
    default = _default_account(monkeypatch, str(other))
    _seed(default, {'hooks': {'Stop': [{'hooks': 5}]}})
    _seed(str(other), {'hooks': {'Stop': [{'hooks': 'junk'}, {'matcher': 'Read'}]}})
    assert hooks.remove_hook('Stop', 0) is True
    assert _json(default)['hooks'] == {}
    assert _json(str(other))['hooks']['Stop'] == [{'hooks': 'junk'}, {'matcher': 'Read'}]


@pytest.mark.parametrize('value', [[{'Stop': VALID}], 'junk'])
def test_a_top_level_hooks_that_is_not_an_object_lists_without_crashing(acct, monkeypatch, value):
    _seed(acct, {'hooks': value})
    seen = _menu_texts(monkeypatch)
    hooks.hooks_menu(cfgdir=acct)
    assert seen


@pytest.mark.parametrize('value', [[{'Stop': VALID}], 'junk'])
def test_a_top_level_hooks_that_is_not_an_object_refuses_remove_and_move_untouched(acct, value):
    _seed(acct, {'hooks': value})
    before = _raw(acct)
    assert hooks.remove_hook('Stop', 0, cfgdir=acct) is False
    assert hooks.set_hook_enabled('Stop', 0, False, cfgdir=acct) is False
    assert _raw(acct) == before


@pytest.mark.parametrize('value', [[{'Stop': VALID}], 'junk'])
def test_a_top_level_hooks_that_is_not_an_object_refuses_add_untouched(acct, value):
    _seed(acct, {'hooks': value})
    before = _raw(acct)
    ok, err = hooks.add_hook('Stop', 'echo hi', cfgdir=acct)
    assert ok is False and err
    assert _raw(acct) == before


@pytest.mark.parametrize('value', ['oops', 5, {'a': 1}])
def test_an_event_value_that_is_not_a_list_lists_and_refuses_add_untouched(acct, monkeypatch, value):
    _seed(acct, {'hooks': {'Stop': value}})
    seen = _menu_texts(monkeypatch)
    hooks.hooks_menu(cfgdir=acct)
    assert seen
    before = _raw(acct)
    ok, err = hooks.add_hook('Stop', 'echo hi', cfgdir=acct)
    assert ok is False and err
    assert _raw(acct) == before


def test_a_move_into_a_malformed_disabled_block_is_refused_untouched(acct):
    _seed(acct, {'hooks': {'Stop': [VALID]}, 'hooks_disabled': 'junk'})
    before = _raw(acct)
    assert hooks.set_hook_enabled('Stop', 0, False, cfgdir=acct) is False
    assert _raw(acct) == before


def test_add_from_template_refuses_a_malformed_block_untouched(acct, monkeypatch):
    key, tpl = next(iter(hooks.TEMPLATES.items()))
    monkeypatch.setattr(hooks, 'menu', lambda items, title='': key)
    monkeypatch.setattr(hooks, 'flash', lambda *a, **k: None)
    _seed(acct, {'hooks': [tpl['entry']]})
    before = _raw(acct)
    hooks._add_template(acct)
    assert _raw(acct) == before


@pytest.mark.parametrize('matcher', [5, ['Bash'], {'tool': 'Bash'}, None])
def test_a_non_string_matcher_lists_and_removes(acct, monkeypatch, matcher):
    entry = {'hooks': [{'type': 'command', 'command': 'echo m-hook'}]}
    if matcher is not None:
        entry['matcher'] = matcher
    _seed(acct, {'hooks': {'Stop': [entry]}})
    seen = _menu_texts(monkeypatch)
    hooks.hooks_menu(cfgdir=acct)
    assert any('echo m-hook' in t for t in seen[0])
    assert hooks.remove_hook('Stop', 0, cfgdir=acct) is True
    assert 'hooks' not in _json(acct) or _json(acct)['hooks'] == {}
