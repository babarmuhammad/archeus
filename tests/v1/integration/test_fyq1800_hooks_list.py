"""Row 37, list only: which hooks an account and a project have, read only.
Every file is made in a temporary folder; no command is run or looked up."""

import json
import os
import subprocess

import pytest

from archeus.harnesses import sources
from v1.judge.http import TUNNEL, TempCore

from .test_fyq1776_opt_ins_available import _get as _available
from .test_fyq1776_opt_ins_available import _plugin, _post, _scoped, _write

TOKEN = 'ghp_' + 'A1b2C3d4E5f6G7h8J9'


def _hook(command, **extra):
    return dict({'type': 'command', 'command': command}, **extra)


def _group(*hooks, matcher=None):
    return dict({'hooks': list(hooks)}, **({} if matcher is None else {'matcher': matcher}))


@pytest.fixture
def w(archeus_home, tmp_path, monkeypatch):
    monkeypatch.setattr(sources, 'MANAGED', str(tmp_path / 'managed.json'))
    home, root = str(tmp_path / 'home'), str(tmp_path / 'proj')
    os.makedirs(home)
    _write(os.path.join(root, 'README.md'), 'p\n')
    for args in (['init', '-q'], ['add', '-A'],
                 ['-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-qm', 'init']):
        subprocess.run(['git', *args], cwd=root, check=True, capture_output=True)
    tc = TempCore(archeus_home).start()
    tc.account_home, tc.root, tc.managed = home, root, str(tmp_path / 'managed.json')
    tc.acc = _post(tc, '/v1/accounts', harness_id='fake', label='Work', auth_kind='api_key',
                   home_ref=home).json()['id']
    tc.prj = _post(tc, '/v1/projects', name='p', root_paths=[root]).json()['project']['id']
    yield tc
    tc.stop(kill=True)


def _get(tc, owner, **kw):
    return tc.http('GET', '/v1/opt-ins/hooks?owner=' + owner, **kw)


def _list(tc, owner):
    r = _get(tc, owner)
    assert r.status == 200, r.body
    return r.json()


def _by_command(got):
    return {h['command']: h for h in got['hooks']}


def _settings(tc, name, obj):
    base = tc.account_home if name == 'account' else os.path.join(tc.root, '.claude')
    _write(os.path.join(base, 'settings.local.json' if name == 'local' else 'settings.json'), obj)


def test_an_account_lists_each_hook_with_when_matcher_timeout_and_source(w):
    _settings(w, 'account', {
        'env': {'K': 'envsecret-9x'}, 'permissions': {'allow': ['Bash(permsecret-9x)']},
        'hooks': {'PreToolUse': [_group(_hook('guard', timeout=30), matcher='Bash|Edit')],
                  'Stop': [_group({'type': 'prompt', 'prompt': 'promptsecret-9x'})],
                  'SomethingNew': [_group(_hook('later'))]},
        'hooks_disabled': {'SessionStart': [_group(_hook('parked'))]}})
    got = _list(w, w.acc)
    rows = _by_command(got)
    assert rows['guard'] == {
        'event': 'PreToolUse', 'when': 'before Claude runs a tool', 'matcher': 'Bash|Edit',
        'type': 'command', 'command': 'guard', 'cut': False, 'timeout': 30,
        'source': 'account', 'from': 'this account’s settings', 'on': True, 'off': None}
    assert rows['later']['event'] == rows['later']['when'] == 'SomethingNew'
    assert rows[None]['type'] == 'prompt'
    assert rows['parked']['on'] is False and 'old Archeus app' in rows['parked']['off']
    assert got['unreadable'] == [] and got['skipped'] == 0 and got['more'] == 0
    assert got['read'] is True
    assert any('Codex' in n for n in got['notes'])
    assert 'secret-9x' not in json.dumps(got)


def test_a_project_lists_shared_and_local_hooks_apart(w):
    _settings(w, 'project', {'hooks': {'PreToolUse': [_group(_hook('shared'))]}})
    _settings(w, 'local', {'hooks': {'PostToolUse': [_group(_hook('mine'))]}})
    rows = _by_command(_list(w, w.prj))
    assert {c: h['source'] for c, h in rows.items()} == {'shared': 'project', 'mine': 'local'}
    assert rows['mine']['from'] == 'this project’s local settings'


def test_plugin_hooks_say_their_plugin_and_whether_it_is_enabled(w):
    on = _plugin(w.account_home, 'tool@mkt', {
        '.claude-plugin/plugin.json': {'name': 'tool'},
        'hooks/hooks.json': {'hooks': {'Stop': [_group(_hook('from-tool'))]}}})
    off = _plugin(w.account_home, 'docs@mkt', {
        '.claude-plugin/plugin.json': {
            'hooks': {'Stop': [_group(_hook('from-docs'))]}}})
    _write(os.path.join(w.account_home, 'plugins', 'installed_plugins.json'), {
        'version': 2, 'plugins': {'tool@mkt': [{'installPath': on}],
                                  'docs@mkt': [{'installPath': off}]}})
    _settings(w, 'account', {'enabledPlugins': {'tool@mkt': True, 'gone@mkt': True}})
    got = _list(w, w.acc)
    rows = _by_command(got)
    assert rows['from-tool']['source'] == 'plugin' and rows['from-tool']['on'] is True
    assert 'tool@mkt' in rows['from-tool']['from']
    assert rows['from-docs']['on'] is False and 'not enabled' in rows['from-docs']['off']
    assert any('gone@mkt' in u['file'] and 'not installed' in u['error'] for u in got['unreadable'])
    _settings(w, 'project', {'enabledPlugins': {'docs@mkt': True}})
    prj = _by_command(_list(w, w.prj))
    assert set(prj) == {'from-docs'} and prj['from-docs']['on'] is True
    assert 'account Work' in prj['from-docs']['from']


def test_managed_settings_hooks_are_listed_and_disable_all_hooks_is_said(w):
    _write(w.managed, {'hooks': {'Stop': [_group(_hook('org'))]}})
    _settings(w, 'account', {'disableAllHooks': True})
    got = _list(w, w.acc)
    assert _by_command(got)['org']['source'] == 'managed'
    assert any('disableAllHooks' in n for n in got['notes'])


def test_a_malformed_group_is_skipped_and_counted(w):
    _settings(w, 'account', {'hooks': {
        'PreToolUse': ['nonsense', {'hooks': 'no'}, _group('text', {'type': 'command'},
                                                          _hook('good'))],
        'Stop': 7}})
    got = _list(w, w.acc)
    assert [h['command'] for h in got['hooks']] == ['good']
    assert got['skipped'] == 5


def test_a_file_that_cannot_be_read_is_named_with_the_reason(w):
    _settings(w, 'account', '{not json')
    got = _list(w, w.acc)
    assert got['hooks'] == []
    assert got['unreadable'] == [{'file': 'this account’s settings (settings.json)',
                                  'error': 'not JSON'}]


def test_a_login_folder_that_is_not_there_is_not_an_empty_list(w):
    os.rmdir(w.account_home)
    got = _list(w, w.acc)
    assert got['unreadable'] and got['read'] is False


def test_the_list_and_each_text_are_bounded_and_say_it(w):
    _settings(w, 'account', {'hooks': {'Stop': [
        _group(_hook('x' * 4000, timeout='soon'), matcher='m' * 900),
        _group(*[_hook('c%d' % i) for i in range(260)])]}})
    got = _list(w, w.acc)
    assert len(got['hooks']) == 200 and got['more'] == 61
    first = got['hooks'][0]
    assert first['cut'] is True and len(first['command']) == 500
    assert len(first['matcher']) == 200 and first['timeout'] is None


def test_the_files_that_could_not_be_read_are_bounded_too(w):
    _settings(w, 'account', {'enabledPlugins': {'p%03d@mkt' % i: True for i in range(80)}})
    got = _list(w, w.acc)
    assert len(got['unreadable']) == 50
    assert any(n.startswith('30 more files') for n in got['notes'])


def test_a_token_control_characters_and_homes_never_leave(w):
    script = os.path.join(w.account_home, 'hooks', 'run.sh')
    _settings(w, 'account', {'hooks': {'Stop': [
        _group(_hook('curl -H "Authorization: Bearer %s" x' % TOKEN)),
        _group(_hook('a %s\u0000%s b' % (TOKEN[:6], TOKEN[6:]))),
        _group(_hook('one\ntwo\u001b[31m')),
        _group(_hook('sh %s' % script), matcher=TOKEN)]}})
    got = _list(w, w.acc)
    text = json.dumps(got)
    assert TOKEN[6:] not in text and '[redacted]' in text
    assert 'one two[31m' in [h['command'] for h in got['hooks']]
    assert w.account_home not in text and json.dumps(w.account_home)[1:-1] not in text
    assert any('its home' in h['command'] for h in got['hooks'])


def test_the_count_of_today_matches_the_switched_on_commands(w):
    _settings(w, 'account', {
        'hooks': {'Stop': [_group(_hook('a'), _hook('b'))]},
        'hooks_disabled': {'Stop': [_group(_hook('c'))]}})
    r = _available(w, w.acc)
    own = [i for i in r.json()['items'] if i['kind'] == 'source'][0]
    assert own['brings'] == '2 hooks'
    assert sum(h['on'] for h in _list(w, w.acc)['hooks']) == 2


def test_a_caller_without_admin_or_not_on_this_computer_is_refused(w):
    token = _scoped(w, ['observe', 'control'])
    assert _get(w, w.acc, token=token).status == 403
    admin = _scoped(w, ['observe', 'control', 'admin'])
    far = _get(w, w.acc, token=admin, headers={'Host': TUNNEL})
    assert far.status == 403, far.body
    assert _get(w, 'prj_nope').status == 404
