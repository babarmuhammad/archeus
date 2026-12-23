"""Rows 33-35 (Q469): what is installed for an account or a project, and whether
the runs Archeus starts load it. Every file is made in a temporary folder."""

import json
import os
import subprocess
from urllib.parse import parse_qs, urlparse

import pytest

from archeus.core.application import optins
from archeus.core.domain import ids
from archeus.harnesses import sources
from v1.judge.http import TempCore, request

SECRETS = ('argsecret-9x', 'envsecret-9x', 'headersecret-9x', 'urlsecret-9x', 'hooksecret-9x',
           'permsecret-9x')


def _write(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(obj if isinstance(obj, str) else json.dumps(obj))


HOOKS = {'PreToolUse': [{'hooks': [{'type': 'command', 'command': 'run hooksecret-9x'}]}]}
SERVER = {'command': 'mcp', 'args': ['argsecret-9x'], 'env': {'K': 'envsecret-9x'},
          'headers': {'Authorization': 'headersecret-9x'},
          'url': 'https://u:urlsecret-9x@example.invalid'}


def _plugin(home, name, files):
    d = os.path.join(home, 'plugins', 'cache', name.split('@')[0])
    for rel, obj in files.items():
        _write(os.path.join(d, rel), obj)
    return d


@pytest.fixture
def w(archeus_home, tmp_path, monkeypatch):
    monkeypatch.setattr(sources, 'MANAGED', str(tmp_path / 'no-managed.json'))
    home, root = str(tmp_path / 'home'), str(tmp_path / 'proj')
    _write(os.path.join(home, 'settings.json'), {
        'hooks': HOOKS, 'permissions': {'allow': ['Bash(permsecret-9x)']}})
    _write(os.path.join(home, '.claude.json'), {'mcpServers': {'gh': SERVER}})
    _write(os.path.join(home, 'skills', 'mine', 'SKILL.md'), '# mine\n')
    hooked = _plugin(home, 'tool@mkt', {
        '.claude-plugin/plugin.json': {'name': 'tool'}, 'hooks/hooks.json': {'hooks': HOOKS},
        'skills/fmt/SKILL.md': '# fmt\n', '.mcp.json': {'mcpServers': {'inner': SERVER}}})
    plain = _plugin(home, 'docs@mkt', {'skills/write/SKILL.md': '# write\n'})
    _write(os.path.join(home, 'plugins', 'installed_plugins.json'), {'version': 2, 'plugins': {
        'tool@mkt': [{'installPath': hooked}], 'docs@mkt': [{'installPath': plain}]}})
    _write(os.path.join(root, '.claude', 'settings.json'), {'hooks': HOOKS})
    _write(os.path.join(root, '.claude', 'skills', 'ship', 'SKILL.md'), '# ship\n')
    _write(os.path.join(root, '.mcp.json'), {'mcpServers': {'db': SERVER}})
    for args in (['init', '-q'], ['add', '-A'],
                 ['-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-qm', 'init']):
        subprocess.run(['git', *args], cwd=root, check=True, capture_output=True)
    tc = TempCore(archeus_home).start()
    tc.home, tc.account_home, tc.root, tc.tmp = archeus_home, home, root, str(tmp_path)
    tc.acc = _post(tc, '/v1/accounts', harness_id='fake', label='Work', auth_kind='api_key',
                   home_ref=home).json()['id']
    tc.prj = _post(tc, '/v1/projects', name='p', root_paths=[root]).json()['project']['id']
    yield tc
    tc.stop(kill=True)


def _post(tc, path, token=None, **body):
    r = tc.http('POST', path, body=dict(body, idempotency_key=ids.new_ulid()),
                **({'token': token} if token else {}))
    if not token:
        assert r.status in (200, 201, 409), r.body
    return r


def _get(tc, owner, **kw):
    return tc.http('GET', '/v1/opt-ins/available?owner=' + owner, **kw)


def _items(tc, owner):
    r = _get(tc, owner)
    assert r.status == 200, r.body
    return {(i['kind'], i['name']): i for i in r.json()['items']}


def _switch(tc, owner, kind, name, on, **extra):
    return _post(tc, '/v1/opt-ins', owner_id=owner, kind=kind, name=name, opted_in=on, **extra)


def _next_run(tc):
    """The next run's inventory, through the functions the adapter calls."""
    with tc.core.db.read() as r:
        opts = optins.effective(r, account_id=tc.acc, project_id=tc.prj)
        pins = optins.pins(r, account_id=tc.acc, project_id=tc.prj)
    return sources.take(tc.account_home, tc.root, opts, pins=pins)['flags']


def test_what_is_installed_is_listed_with_its_true_state(w):
    got = _items(w, w.acc)
    assert {k for k in got} == {('source', 'user'), ('plugin', 'tool@mkt'),
                                ('plugin', 'docs@mkt'), ('mcp', 'gh')}
    assert not any(i['on'] or i['opted_in'] or i['fixed'] for i in got.values())
    assert got['source', 'user']['skills'] == ['mine']
    assert got['plugin', 'tool@mkt']['skills'] == ['fmt']
    assert got['plugin', 'tool@mkt']['brings'] == '1 hook, 1 MCP server (never started), 1 skill'
    assert 'tool@mkt' in got['plugin', 'tool@mkt']['confirm']
    assert all(i['confirm'] for i in got.values())               # switching on always asks
    assert got['source', 'user']['title'] == 'this account’s settings'
    assert {i['state'] for i in got.values()} == {'not switched on here'}

    prj = _items(w, w.prj)
    assert {('source', 'project'), ('source', 'local'), ('mcp', 'db'), ('plugin', 'tool@mkt'),
            ('plugin', 'docs@mkt')} == set(prj)
    assert prj['source', 'project']['skills'] == ['ship']
    assert len(prj['mcp', 'db']['digest']) == 64
    assert not any(i['on'] for i in prj.values())


def test_a_switch_decides_what_the_next_run_loads(w):
    assert _next_run(w)['mcp_servers'] == []
    for owner, kind, name in ((w.acc, 'mcp', 'gh'), (w.acc, 'plugin', 'tool@mkt'),
                              (w.acc, 'source', 'user')):
        assert _switch(w, owner, kind, name, True).status == 200
    assert _switch(w, w.prj, 'mcp', 'db', True,
                   shown_digest=_items(w, w.prj)['mcp', 'db']['digest']).status == 200
    f = _next_run(w)
    assert {s['name'] for s in f['mcp_servers']} == {'gh', 'db'}
    assert [p['name'] for p in f['plugin_dirs']] == ['tool@mkt']
    assert f['setting_sources'] == ['user'] and not f['disable_slash_commands']
    assert all(_items(w, w.acc)[k]['on'] for k in
               (('mcp', 'gh'), ('plugin', 'tool@mkt'), ('source', 'user')))
    assert _items(w, w.prj)['mcp', 'db']['on']

    for owner, kind, name in ((w.acc, 'mcp', 'gh'), (w.acc, 'plugin', 'tool@mkt'),
                              (w.acc, 'source', 'user'), (w.prj, 'mcp', 'db')):
        assert _switch(w, owner, kind, name, False).status == 200
    f = _next_run(w)
    assert (f['mcp_servers'], f['plugin_dirs'], f['setting_sources']) == ([], [], [])
    assert f['disable_slash_commands']


def test_a_plugin_its_settings_source_loads_is_on_and_cannot_be_switched_alone(w):
    _write(os.path.join(w.account_home, 'settings.json'), {'enabledPlugins': {'tool@mkt': True}})
    assert _items(w, w.acc)['plugin', 'tool@mkt']['on'] is False
    _switch(w, w.acc, 'source', 'user', True)
    got = _items(w, w.acc)['plugin', 'tool@mkt']
    assert got['on'] and not got['opted_in'] and 'this account’s settings' in got['fixed']
    _write(os.path.join(w.account_home, 'settings.json'), {'enabledPlugins': {'ghost@mkt': True}})
    ghost = _items(w, w.acc)['plugin', 'ghost@mkt']
    assert not ghost['on'] and ghost['fixed'] == 'It is not installed.'


def test_a_project_mcp_file_changed_after_it_was_shown_is_refused(w):
    shown = _items(w, w.prj)['mcp', 'db']['digest']
    _write(os.path.join(w.root, '.mcp.json'), {'mcpServers': {'db': {'command': 'other'}}})
    r = _switch(w, w.prj, 'mcp', 'db', True, shown_digest=shown)
    assert r.status == 409, r.body
    assert w.http('GET', '/v1/opt-ins').json()['opt_ins'] == []
    now = _items(w, w.prj)['mcp', 'db']['digest']
    assert _switch(w, w.prj, 'mcp', 'db', True, shown_digest=now).status == 200
    # and a later change takes it off again, saying so
    _write(os.path.join(w.root, '.mcp.json'), {'mcpServers': {'db': SERVER}})
    got = _items(w, w.prj)['mcp', 'db']
    assert got['opted_in'] and not got['on'] and 'changed' in got['note']


def test_a_broken_file_is_said_so(w):
    _write(os.path.join(w.account_home, 'settings.json'), '{broken')
    _write(os.path.join(w.account_home, 'plugins', 'installed_plugins.json'), '[1]')
    body = _get(w, w.acc).json()
    assert {u['file'] for u in body['unreadable']} == {'settings.json',
                                                       'plugins/installed_plugins.json'}


def test_nothing_of_a_definition_or_a_path_is_sent(w):
    for owner in (w.acc, w.prj):
        r = _get(w, owner)
        assert r.status == 200 and r.json()['items'], r.body
        raw = r.body
        raw = raw if isinstance(raw, str) else raw.decode('utf-8')
        for s in SECRETS + ('example.invalid',):
            assert s not in raw, s
        assert os.path.basename(w.tmp) not in raw


def test_an_opted_in_plugin_no_longer_installed_is_shown_and_switches_off(w):
    _switch(w, w.acc, 'plugin', 'gone@mkt', True)
    got = _items(w, w.acc)['plugin', 'gone@mkt']
    assert got['opted_in'] and not got['on'] and got['fixed'] is None and 'installed' in got['note']
    assert _switch(w, w.acc, 'plugin', 'gone@mkt', False).status == 200
    assert not _items(w, w.acc).get(('plugin', 'gone@mkt'), {}).get('opted_in')


def _scoped(tc, scopes):
    code = parse_qs(urlparse(tc.core.launch_url(scopes)).fragment)['launch'][0]
    r = request(tc.base_url, 'POST', '/v1/devices/launch/redeem',
                body={'code': code, 'platform': 'desktop'})
    assert r.status == 200, r.body
    return r.json()['token']


def test_observe_cannot_read_and_control_cannot_switch(w):
    observe, control = _scoped(w, ['observe']), _scoped(w, ['observe', 'control'])
    assert _get(w, w.acc, token=observe).status == 403
    assert _get(w, w.acc, token=control).status == 200
    r = _post(w, '/v1/opt-ins', token=control, owner_id=w.acc, kind='mcp', name='gh',
              opted_in=True)
    assert r.status == 403, r.body


def test_an_unknown_owner_is_not_found(w):
    assert _get(w, w.acc).status == 200
    for owner in (ids.new_id('account'), ids.new_id('project'), 'nobody', ''):
        assert _get(w, owner).status == 404, owner


def _account(w, label, plugins):
    """A second account with its own login folder and plugin copies."""
    home = os.path.join(w.tmp, label)
    index = {}
    for name, files in plugins.items():
        index[name] = [{'installPath': _plugin(home, name, files)}]
    _write(os.path.join(home, 'plugins', 'installed_plugins.json'),
           {'version': 2, 'plugins': index})
    return _post(w, '/v1/accounts', harness_id='fake', label=label, auth_kind='api_key',
                 home_ref=home).json()['id']


def test_switching_on_asks_even_when_nothing_was_counted(w):
    # a command setting, a hooks file named by path and an http hook are none of them counted
    _write(os.path.join(w.account_home, 'settings.json'), {'apiKeyHelper': 'run x'})
    _account(w, 'other', {
        'byname@mkt': {'.claude-plugin/plugin.json': {'hooks': './h.json'},
                       'h.json': {'hooks': HOOKS}},
        'web@mkt': {'hooks/hooks.json': {'hooks': {'Stop': [{'hooks': [
            {'type': 'http', 'url': 'https://example.invalid'}]}]}}}})
    for owner in (w.acc, w.prj):
        for key, i in _items(w, owner).items():
            assert i['confirm'], (owner, key)
            if i['kind'] != 'mcp':
                assert 'Archeus does not count' in i['confirm'], (owner, key)


def test_a_projects_plugin_is_judged_by_every_installed_copy(w):
    _account(w, 'other', {'docs@mkt': {'hooks/hooks.json': {'hooks': HOOKS},
                                       'skills/extra/SKILL.md': '# extra'}})
    got = _items(w, w.prj)['plugin', 'docs@mkt']
    assert '1 hook' in got['brings'] and got['skills'] == ['extra', 'write']
    assert 'copies differ' in got['note'] and '1 hook' in got['confirm']


def test_a_plugin_no_copy_of_which_can_be_read_has_unknown_contents(w):
    _write(os.path.join(w.account_home, 'plugins', 'cache', 'docs', '.claude-plugin',
                        'plugin.json'), '{broken')
    got = _items(w, w.prj)['plugin', 'docs@mkt']
    assert got['brings'] == 'contents that are not known'
    assert 'could not read what it brings' in got['confirm'] and 'Counted' not in got['confirm']


def test_the_list_says_who_else_has_it_switched_on(w):
    _switch(w, w.acc, 'plugin', 'tool@mkt', True)
    got = _items(w, w.prj)['plugin', 'tool@mkt']
    assert got['state'] == 'not switched on here'
    assert got['elsewhere'] == 'Also switched on for account Work.'
    assert _next_run(w)['plugin_dirs']                          # and the run does load it
    assert _items(w, w.acc)['plugin', 'tool@mkt']['elsewhere'] is None
    _switch(w, w.acc, 'plugin', 'tool@mkt', False)
    _switch(w, w.prj, 'plugin', 'tool@mkt', True)
    got = _items(w, w.acc)['plugin', 'tool@mkt']
    assert got['state'] == 'not switched on here'
    assert got['elsewhere'] == 'Also switched on for project p.'
    assert _next_run(w)['plugin_dirs']


def test_a_plugin_loaded_through_the_others_settings_is_said(w):
    _write(os.path.join(w.account_home, 'settings.json'), {'enabledPlugins': {'tool@mkt': True}})
    _switch(w, w.acc, 'source', 'user', True)
    assert _items(w, w.prj)['plugin', 'tool@mkt']['elsewhere'] \
        == 'Also switched on for account Work.'


def test_a_server_of_the_same_name_elsewhere_is_said(w):
    _write(os.path.join(w.root, '.mcp.json'), {'mcpServers': {'gh': {'command': 'x'}}})
    _switch(w, w.acc, 'mcp', 'gh', True)
    got = _items(w, w.prj)['mcp', 'gh']
    assert 'account Work' in got['elsewhere'] and 'same name' in got['elsewhere']
    _switch(w, w.acc, 'mcp', 'gh', False)
    _switch(w, w.prj, 'mcp', 'gh', True, shown_digest=got['digest'])
    got = _items(w, w.acc)['mcp', 'gh']
    assert 'project p' in got['elsewhere'] and 'same name' in got['elsewhere']


def test_a_projects_plugin_names_the_accounts_that_load_it(w):
    _account(w, 'bare', {})
    _switch(w, w.prj, 'plugin', 'tool@mkt', True)
    got = _items(w, w.prj)['plugin', 'tool@mkt']
    assert got['on'] and 'only on account Work' in got['note']


def test_a_settings_row_counts_the_hooks_of_its_plugins(w):
    _write(os.path.join(w.account_home, 'settings.json'), {'enabledPlugins': {'tool@mkt': True}})
    got = _items(w, w.acc)['source', 'user']
    assert '1 hook from its plugins' in got['brings']


def test_a_managed_plugin_that_is_opted_in_can_be_switched_off(w, tmp_path, monkeypatch):
    _write(str(tmp_path / 'managed.json'), {'enabledPlugins': {'tool@mkt': True}})
    monkeypatch.setattr(sources, 'MANAGED', str(tmp_path / 'managed.json'))
    _switch(w, w.acc, 'plugin', 'tool@mkt', True)
    got = _items(w, w.acc)['plugin', 'tool@mkt']
    assert got['fixed'] is None and got['opted_in'] and got['state'] == 'always on'
    assert 'Managed settings' in got['note']


def test_a_long_skill_name_is_cut(w):
    _account(w, 'long', {'l@mkt': {
        '.claude-plugin/plugin.json': {'skills': 'one'},
        'one/SKILL.md': 'name: ' + 'n' * 500 + '\n---\n'}})
    (name,) = _items(w, w.prj)['plugin', 'l@mkt']['skills']
    assert len(name) == sources.NAME_MAX


def test_a_name_that_cleaning_alters_can_still_be_switched_off(w):
    secret = 'sk-abcdefgh12345678'
    _switch(w, w.acc, 'plugin', secret, True)
    r = _get(w, w.acc)
    assert secret not in (r.body if isinstance(r.body, str) else r.body.decode('utf-8'))
    (item,) = [i for i in r.json()['items'] if i['opted_in']]
    assert item['name'] != secret and item['opt_in_id'] and not item['fixed']
    done = _switch(w, w.acc, 'plugin', item['name'], False, opt_in_id=item['opt_in_id'])
    assert done.status == 200, done.body
    assert not [o for o in w.http('GET', '/v1/opt-ins').json()['opt_ins'] if o['opted_in']]


def test_an_id_switches_off_only_its_owners_row_and_never_on(w):
    row = _switch(w, w.acc, 'mcp', 'gh', True).json()['opt_in']
    for owner, on in ((w.prj, False), (w.acc, True)):
        r = w.http('POST', '/v1/opt-ins', body={
            'owner_id': owner, 'kind': 'mcp', 'name': 'gh', 'opted_in': on,
            'opt_in_id': row['id'], 'idempotency_key': ids.new_ulid()})
        assert r.status in (400, 404), r.body
    assert w.http('GET', '/v1/opt-ins').json()['opt_ins'][0]['opted_in']


def test_the_isolated_sentence_is_shown_only_where_such_a_run_can_happen(w, monkeypatch):
    from archeus.node import isolation
    assert not any('sealed off' in n for n in _get(w, w.acc).json()['notes'])
    monkeypatch.setattr(isolation, 'PRODUCTION_DISPATCH_ENABLED', True)
    assert any('sealed off' in n for n in _get(w, w.acc).json()['notes'])


def test_the_sentence_about_two_servers_of_one_name_is_what_a_run_gets(w):
    _write(os.path.join(w.root, '.mcp.json'), {'mcpServers': {'gh': {'command': 'projects'}}})
    _switch(w, w.prj, 'mcp', 'gh', True, shown_digest=_items(w, w.prj)['mcp', 'gh']['digest'])

    def used():
        servers = _next_run(w)['mcp_servers']
        return sources.mcp_config(w.account_home, w.root, servers)['mcpServers']['gh']['command']

    assert used() == 'projects'                  # the account's is not switched on
    _switch(w, w.acc, 'mcp', 'gh', True)
    assert used() == SERVER['command']           # both on: the account's
    assert 'when both are switched on' in _items(w, w.acc)['mcp', 'gh']['elsewhere']
    assert 'not this one' in _items(w, w.prj)['mcp', 'gh']['elsewhere']


def test_an_account_without_a_folder_loads_no_settings_whatever_was_switched_on(w):
    # without a folder the CLI would read the default login's settings, which this list never saw
    acc = _post(w, '/v1/accounts', harness_id='fake', label='No folder', auth_kind='api_key').json()['id']
    row = _items(w, acc)['source', 'user']
    assert (row['fixed'], row['confirm']) == (
        'Archeus has no settings of this account to load, so there is nothing to switch on.', None)
    _switch(w, acc, 'source', 'user', True)                     # by an older client
    row = _items(w, acc)['source', 'user']
    assert (row['on'], row['opted_in'], row['fixed']) == (False, True, None)
    assert row['state'] == 'switched on here, but not loaded'
    flags = sources.take(None, w.root, (('account', 'source', 'user'),))['flags']
    assert flags['setting_sources'] == []


def test_a_copy_read_only_in_part_still_counts_what_was_read(w):
    _account(w, 'other', {'docs@mkt': {'hooks/hooks.json': {'hooks': HOOKS},
                                       '.mcp.json': '{broken', 'skills/write/SKILL.md': '# write'}})
    row = _items(w, w.prj)['plugin', 'docs@mkt']
    assert row['brings'] == '1 hook, 1 skill' and '1 hook' in row['confirm']
    assert 'An installed copy could not be read in full, so more may run.' in row['note']


def test_an_off_plugin_is_not_said_to_be_loaded(w):
    _account(w, 'bare', {})
    row = _items(w, w.prj)['plugin', 'tool@mkt']
    assert not row['on'] and row['note'].startswith('When switched on, a run loads it only on')
    _switch(w, w.prj, 'plugin', 'tool@mkt', True)
    assert _items(w, w.prj)['plugin', 'tool@mkt']['note'].startswith('A run loads it only on')


def test_two_accounts_of_one_label_are_two_accounts(w):
    bare = os.path.join(w.tmp, 'bare')
    os.makedirs(bare)
    _post(w, '/v1/accounts', harness_id='fake', label='Work', auth_kind='api_key', home_ref=bare)
    assert 'only on account Work' in _items(w, w.prj)['plugin', 'tool@mkt']['note']


def test_an_account_without_a_folder_is_not_said_to_load_a_plugin(w):
    acc = _post(w, '/v1/accounts', harness_id='fake', label='No folder', auth_kind='api_key').json()['id']
    _switch(w, acc, 'plugin', 'tool@mkt', True)
    assert _items(w, w.prj)['plugin', 'tool@mkt']['elsewhere'] is None


def test_what_archeus_added_asks_too_before_it_is_switched_on_again(w):
    for k, n in (('verify', 'baseline'), ('context', 'injection')):
        _switch(w, w.prj, k, n, True)
        assert _items(w, w.prj)[k, n]['confirm'] is None
        _switch(w, w.prj, k, n, False)
        assert _items(w, w.prj)[k, n]['confirm'].startswith('Switch on %s' % n)
