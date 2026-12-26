"""fyq1574 (owner answer Q306, 2026-12-12): one comparison rule for every home on the page.

fyq1564 made the server send one key per account home (gui_api._home_key). Harness homes
(gui._harness_payload) and launch targets (harnesses.launch_targets) still carried no key, so
the page fell back to its local pathKey for them. This file pins:

- every harness home and every launch target row carries the same key the account homes get;
- the key rule lives in one place (harnesses.home_key), folds case only where the filesystem does;
- harnessOf, targetOfCfgdir and sameHome compare by the sent key, not by the path spelling.
"""
import json
import os
import shutil

import pytest

from claude_sessions import config as _c
from claude_sessions import denygen, harnesses as _h

from test_fyq1505_plugins_versions_races import _run

NEEDS_NODE = pytest.mark.skipif(shutil.which('node') is None, reason='node not available')


def _registry(monkeypatch, homes_by_hid):
    """A fake machine: `homes_by_hid` = {hid: [(name, dir), ...]}, every harness installed."""
    monkeypatch.setattr(_c, 'load_settings', lambda: {})
    monkeypatch.setattr(_h, 'ids', lambda: list(homes_by_hid))
    monkeypatch.setattr(_h, 'homes', lambda hid=None: list(homes_by_hid.get(hid, [])))
    monkeypatch.setattr(_h, 'home_dir', lambda hid=None: homes_by_hid[hid][0][1])
    monkeypatch.setattr(_h, 'descriptor', lambda hid=None: {
        'label': str(hid).title(), 'home_rel': ['.x'], 'headless_argv': ['-p']})
    monkeypatch.setattr(_h, 'exe', lambda hid=None: '/bin/x')
    monkeypatch.setattr(_h, 'cap', lambda hid, k: (True, ''))
    monkeypatch.setattr(_h, 'disabled', lambda: set())


def _dirs(tmp_path, *names):
    out = []
    for n in names:
        p = tmp_path / n
        p.mkdir()
        out.append(str(p))
    return out


def test_every_harness_home_is_sent_with_its_key(tmp_path, monkeypatch):
    from claude_sessions import gui
    claude_home, codex_home = _dirs(tmp_path, 'claude', 'codex')
    _registry(monkeypatch, {'claude': [('Claude', claude_home)], 'codex': [('Codex', codex_home)]})
    fold = denygen._case_insensitive_fs()
    payload = {h['id']: h for h in gui._harness_payload()}
    assert payload['claude']['home_keys'] == {claude_home: _h.home_key(claude_home, fold)}
    assert payload['codex']['home_keys'] == {codex_home: _h.home_key(codex_home, fold)}
    assert payload['codex']['home_keys'][codex_home]


def test_every_launch_target_row_carries_its_home_key(tmp_path, monkeypatch):
    claude_home, codex_home = _dirs(tmp_path, 'claude', 'codex')
    _registry(monkeypatch, {'claude': [('Claude', claude_home)], 'codex': [('Codex', codex_home)]})
    rows = {r['key']: r for r in _h.launch_targets()}
    assert rows['claude']['cfgdir'] == ''          # the Claude row picks the home by account chips
    assert rows['claude']['cfgdir_key'] == ''      # no home named, so nothing to key
    assert rows['codex']['cfgdir_key'] == _h.home_key(codex_home, denygen._case_insensitive_fs())
    assert rows['codex']['cfgdir_key']


@pytest.mark.skipif(os.name != 'nt', reason='backslash is a separator on Windows only')
def test_two_spellings_of_one_windows_home_share_a_key(tmp_path):
    home = tmp_path / 'alt'
    home.mkdir()
    assert _h.home_key(str(home).replace('\\', '/'), True) == _h.home_key(str(home), True)


@pytest.mark.parametrize('fold', [True, False])
def test_key_folds_case_only_where_the_filesystem_folds(tmp_path, fold):
    home = tmp_path / 'Mixed'
    home.mkdir()
    k = _h.home_key(str(home), fold)
    plain = os.path.normcase(os.path.realpath(str(home)))
    assert k == (plain.lower() if fold else plain)


def test_home_key_is_the_one_rule_account_homes_use():
    # gui_api keeps no copy of the rule: its account keys come from harnesses.home_key
    from claude_sessions import gui_api
    assert not hasattr(gui_api, '_home_key')


@NEEDS_NODE
def test_target_lookup_compares_the_sent_keys_for_two_spellings():
    # a junction: the launch target names the link, the harness home names the real dir;
    # both carry the key the server computed (realpath), so they are one home on the page
    got = _run("""
        ST = { harnesses: [{ id: 'claude', homes: ['C:\\\\Users\\\\X\\\\.claude'], home_keys: { 'C:\\\\Users\\\\X\\\\.claude': 'KC' } },
                           { id: 'codex', homes: ['C:\\\\Data\\\\real\\\\.codex'], home_keys: { 'C:\\\\Data\\\\real\\\\.codex': 'KX' } }],
               launch_targets: [{ key: 'claude', kind: 'harness', hid: 'claude', cfgdir: '' },
                                { key: 'codex', kind: 'harness', hid: 'codex', cfgdir: 'C:\\\\Users\\\\X\\\\link', cfgdir_key: 'KX' }] };
        return { target: targetOfCfgdir('C:\\\\Data\\\\real\\\\.codex') };
    """)
    assert got['target'] == 'codex'


@NEEDS_NODE
def test_harness_lookup_compares_the_sent_keys_for_two_spellings():
    got = _run("""
        ST = { harnesses: [{ id: 'claude', homes: ['C:\\\\Users\\\\X\\\\.claude'], home_keys: { 'C:\\\\Users\\\\X\\\\.claude': 'KC' } },
                           { id: 'codex', homes: ['C:\\\\Users\\\\X\\\\link'],
                             home_keys: { 'C:\\\\Users\\\\X\\\\link': 'KX', 'C:\\\\Data\\\\real\\\\.codex': 'KX' } }],
               launch_targets: [] };
        return { harness: harnessOf('C:\\\\Data\\\\real\\\\.codex').id };
    """)
    assert got['harness'] == 'codex'


@NEEDS_NODE
def test_a_value_no_list_keys_compares_as_written():
    # fyq1579: no key left means no fold either (pathKey is gone). The exact spelling still
    # matches; a case or separator variant is not folded into the home.
    got = _run("""
        ST = { harnesses: [{ id: 'claude', homes: ['C:\\\\Users\\\\X\\\\.claude'], home_keys: {} },
                           { id: 'codex', homes: ['C:\\\\Users\\\\X\\\\.codex'], home_keys: {} }],
               launch_targets: [{ key: 'codex', kind: 'harness', hid: 'codex', cfgdir: 'C:\\\\Users\\\\X\\\\.codex' }] };
        return { exact: targetOfCfgdir('C:\\\\Users\\\\X\\\\.codex'), variant: targetOfCfgdir('c:/users/x/.codex/') };
    """)
    assert got['exact'] == 'codex'
    assert got['variant'] != 'codex'
