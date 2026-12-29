"""fyq1564 (triage-qwen-T-2759 rows 3, 4, 5, 7, 10; owner answer Q301 2026-12-12):
the server names every account home by one normalised key and the Plugins page
compares keys only.

- row 3: `C:/u/alt` and `C:\\u\\alt` are one home on Windows, so the server sends one
  key for both spellings (os.path.normcase(os.path.realpath(d))).
- row 4: the active home is read per request (get_config_dir), so an account switch
  moves active_dir without a restart. The module attribute config_dir is set once.
- row 10: only the Claude harness gets an active_dir, so the Codex tab does not get
  the Claude home.
- row 7 (page): VER_ACCT stamps the resolved home, not '' (see the node test).
- row 5 (page): harnessOf and targetOfCfgdir no longer fold case locally.
"""
import json
import os
import shutil
import sys

import pytest

from claude_sessions import config as _c
from claude_sessions import denygen, gui_api, harnesses as _h, plugins
from test_fyq1505_plugins_versions_races import _run

NEEDS_NODE = pytest.mark.skipif(shutil.which('node') is None, reason='node not available')
WINDOWS = os.name == 'nt'


def _stub_plugins(monkeypatch):
    monkeypatch.setattr(plugins, 'summary', lambda cfg_dir=None: {
        'plugins': [], 'marketplaces': [], 'can': [], 'readonly': False})
    monkeypatch.setattr(plugins, 'recommendations', lambda cfg_dir=None: [])


def _settings(monkeypatch, home, accounts):
    """Settings in force for the test: the active home is `home`, not the import-time attribute."""
    monkeypatch.delenv('CLAUDE_CONFIG_DIR', raising=False)
    st = {'accounts': accounts, 'claude_config_dir': home}
    monkeypatch.setattr(_c, 'load_settings', lambda: st)
    return st


@pytest.mark.skipif(not WINDOWS, reason='backslash is a separator on Windows only')
def test_two_spellings_of_one_windows_home_get_one_key(tmp_path, monkeypatch):
    home = tmp_path / 'alt'
    home.mkdir()
    slash = str(home).replace('\\', '/')
    back = str(home)
    _stub_plugins(monkeypatch)
    _settings(monkeypatch, back, [{'name': 'Alt', 'dir': slash}])
    out = gui_api.api_plugins({}, None)
    alt = next(a for a in out['accounts'] if a['name'] == 'Alt')
    assert alt['dir'] == slash and out['active_dir'] == back   # two spellings of one home
    assert alt['key'] == out['active_key'] and alt['key']


def test_active_dir_follows_an_account_switch_without_restart(tmp_path, monkeypatch):
    first, second = tmp_path / 'first', tmp_path / 'second'
    first.mkdir()
    second.mkdir()
    _stub_plugins(monkeypatch)
    st = _settings(monkeypatch, str(first), [{'name': 'One', 'dir': str(first)},
                                             {'name': 'Two', 'dir': str(second)}])
    monkeypatch.setattr(_c, 'config_dir', str(first))   # the stale module attribute
    assert gui_api.api_plugins({}, None)['active_dir'] == str(first)
    st['claude_config_dir'] = str(second)                # what api_accounts 'switch' writes
    assert gui_api.api_plugins({}, None)['active_dir'] == str(second)


def test_codex_tab_gets_no_claude_active_dir(tmp_path, monkeypatch):
    codex_home = str(tmp_path / 'codex')
    os.makedirs(codex_home)
    _stub_plugins(monkeypatch)
    _settings(monkeypatch, str(tmp_path / 'claude'), [])
    monkeypatch.setattr(_h, 'of', lambda cfgdir=None: {'id': 'codex' if cfgdir == codex_home else 'claude'})
    monkeypatch.setattr(_h, 'homes', lambda hid: [('Codex', codex_home)] if hid == 'codex' else [])
    out = gui_api.api_plugins({'cfgdir': codex_home}, None)
    assert not out.get('active_dir')
    assert not out.get('active_key')


@pytest.mark.parametrize('fs_insensitive', [True, False])
def test_case_rule_is_the_one_denygen_uses(monkeypatch, fs_insensitive):
    monkeypatch.setattr(denygen, '_case_insensitive_fs', lambda: fs_insensitive)
    _stub_plugins(monkeypatch)
    _settings(monkeypatch, '', [])
    assert gui_api.api_plugins({}, None)['case_insensitive'] is fs_insensitive


@NEEDS_NODE
def test_page_compares_the_server_keys_not_the_paths():
    # the keys are the only thing that can make two dirs one account: spellings that differ
    # only in separator or case, with the same key from the server, are one account
    got = _run("""
        const d = { active_dir: '/h/work', active_key: 'K1', case_insensitive: false,
          accounts: [{ name: 'Work', dir: '/h/work', key: 'K1' },
                     { name: 'Alt', dir: 'C:\\\\u\\\\alt', key: 'K2' },
                     { name: 'Alt2', dir: 'C:/u/alt', key: 'K2' }] };
        PLACCT = '';
        const pg = pgPlugins(NAV_ID);
        const p1 = await take('/api/plugins'); const p2 = await take('/api/versions');
        p1.ok(Object.assign({ plugins: [], marketplaces: [], can: [], readonly: false }, d));
        p2.ok({});
        await pg;
        return { alt: sameAcct('C:\\\\u\\\\alt', 'C:/u/alt'),
                 work: sameAcct('', '/h/work'), workCase: sameAcct('/h/WORK', '/h/work') };
    """)
    assert got['alt'] is True
    assert got['work'] is True
    assert got['workCase'] is False


@NEEDS_NODE
def test_case_only_difference_with_different_keys_stays_two_accounts():
    got = _run("""
        const d = { active_dir: '/h/work', active_key: 'K1', case_insensitive: true,
          accounts: [{ name: 'Work', dir: '/h/work', key: 'K1' },
                     { name: 'WORK', dir: '/h/WORK', key: 'K3' }] };
        PLACCT = '';
        const pg = pgPlugins(NAV_ID);
        const p1 = await take('/api/plugins'); const p2 = await take('/api/versions');
        p1.ok(Object.assign({ plugins: [], marketplaces: [], can: [], readonly: false }, d));
        p2.ok({});
        await pg;
        return { same: sameAcct('/h/WORK', '/h/work') };
    """)
    assert got['same'] is False


@NEEDS_NODE
def test_version_stamp_names_the_resolved_home_not_blank():
    got = _run("""
        PLACCT = '';
        const pg = pgPlugins(NAV_ID);
        const p1 = await take('/api/plugins'); const p2 = await take('/api/versions');
        p1.ok({ active_dir: '/h/work', active_key: 'K1', accounts: [{ name: 'Work', dir: '/h/work', key: 'K1' }],
                plugins: [], marketplaces: [], can: [], readonly: false });
        p2.ok({ claude: { installed: true } });
        await pg;
        return { stamp: VER_ACCT };
    """)
    assert got['stamp'] == '/h/work'


@NEEDS_NODE
def test_harness_lookup_does_not_fold_case_of_a_posix_home():
    got = _run("""
        ST = { harnesses: [{ id: 'claude', homes: ['/h/work'] }, { id: 'codex', homes: ['/h/WORK'] }],
               launch_targets: [{ key: 'claude', cfgdir: '/h/work' }, { key: 'codex', cfgdir: '/h/WORK' }] };
        return { harness: harnessOf('/h/WORK').id, target: targetOfCfgdir('/h/WORK') };
    """)
    assert got['harness'] == 'codex'
    assert got['target'] == 'codex'


@NEEDS_NODE
def test_a_home_no_list_keys_compares_as_written_not_folded():
    # fyq1579 removed pathKey: harnessOf and targetOfCfgdir see homes the Plugins page never
    # keyed (HOMEKEYS empty) and no sent key either. Such a home compares as written, so the
    # exact spelling matches and a case or separator variant does not fold into it.
    got = _run("""
        ST = { harnesses: [{ id: 'claude', homes: ['C:\\\\Users\\\\X\\\\.claude'] },
                           { id: 'codex', homes: ['C:\\\\Users\\\\X\\\\.codex'] }],
               launch_targets: [{ key: 'codex', cfgdir: 'C:\\\\Users\\\\X\\\\.codex' }] };
        return { exact: harnessOf('C:\\\\Users\\\\X\\\\.codex').id,
                 variant: targetOfCfgdir('c:\\\\users\\\\x\\\\.codex') };
    """)
    assert got['exact'] == 'codex'
    assert got['variant'] != 'codex'
