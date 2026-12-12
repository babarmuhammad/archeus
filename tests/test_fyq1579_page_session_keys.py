"""fyq1579 (owner answer Q314): the page compares a session's own home by the key the server sent
with that session row (cfgdir_key), not by a local path fold (the removed pathKey).

The spelling used here is a junction: the session's cfgdir names the link, the launch target names
the real dir. Both carry the same server key, so they are one home. pathKey could not fold that pair.
"""
import shutil

import pytest

from test_fyq1505_plugins_versions_races import _run

NEEDS_NODE = pytest.mark.skipif(shutil.which('node') is None, reason='node not available')


@NEEDS_NODE
def test_hand_off_sort_puts_the_session_own_home_first_by_its_sent_key():
    got = _run("""
        ST = { accounts: [{ name: 'Claude', dir: 'C:\\\\Users\\\\X\\\\.claude' }],
               harnesses: [{ id: 'claude', homes: ['C:\\\\Users\\\\X\\\\.claude'],
                             home_keys: { 'C:\\\\Users\\\\X\\\\.claude': 'KC' } }],
               launch_targets: [{ key: 'codex', kind: 'harness', hid: 'codex', label: 'Codex',
                                  cfgdir: 'C:\\\\Data\\\\real\\\\.codex', cfgdir_key: 'KX', caps: {} }] };
        SESS = [{ sid: 'abcdefgh', title: 't', account: 'x', encoded: 'e',
                  cfgdir: 'C:\\\\Users\\\\X\\\\link', cfgdir_key: 'KX' }];
        await handoffS(0);
        return { first: asked[0][1][0].options[0][0] };
    """)
    assert got['first'] == 'C:\\Data\\real\\.codex'


@NEEDS_NODE
def test_target_of_a_session_uses_the_key_sent_with_the_session_row():
    got = _run("""
        ST = { harnesses: [], launch_targets: [
                 { key: 'claude', kind: 'harness', hid: 'claude', cfgdir: '', caps: {} },
                 { key: 'codex', kind: 'harness', hid: 'codex', label: 'Codex',
                   cfgdir: 'C:\\\\Data\\\\real\\\\.codex', cfgdir_key: 'KX', caps: {} }] };
        SESS = [{ sid: 'abcdefgh', cfgdir: 'C:\\\\Users\\\\X\\\\link', cfgdir_key: 'KX' }];
        return { target: targetOfCfgdir('C:\\\\Users\\\\X\\\\link') };
    """)
    assert got['target'] == 'codex'


@NEEDS_NODE
def test_target_of_a_recent_session_uses_the_key_sent_with_it():
    got = _run("""
        ST = { harnesses: [], recent: [{ cfgdir: 'C:\\\\Users\\\\X\\\\link', cfgdir_key: 'KX' }],
               launch_targets: [
                 { key: 'claude', kind: 'harness', hid: 'claude', cfgdir: '', caps: {} },
                 { key: 'codex', kind: 'harness', hid: 'codex', label: 'Codex',
                   cfgdir: 'C:\\\\Data\\\\real\\\\.codex', cfgdir_key: 'KX', caps: {} }] };
        SESS = [];
        return { target: targetOfCfgdir('C:\\\\Users\\\\X\\\\link') };
    """)
    assert got['target'] == 'codex'


@NEEDS_NODE
def test_hand_off_sort_keeps_the_plain_own_home_first():
    got = _run("""
        ST = { accounts: [{ name: 'Work', dir: '/h/work' }, { name: 'Other', dir: '/h/other' }],
               harnesses: [{ id: 'claude', homes: ['/h/work', '/h/other'],
                             home_keys: { '/h/work': 'K1', '/h/other': 'K2' } }],
               launch_targets: [] };
        SESS = [{ sid: 'abcdefgh', cfgdir: '/h/other', cfgdir_key: 'K2' }];
        await handoffS(0);
        return { first: asked[0][1][0].options[0][0] };
    """)
    assert got['first'] == '/h/other'


@NEEDS_NODE
def test_an_account_home_from_the_state_compares_by_its_sent_key():
    # an account dir (ST.accounts) and a session's cfgdir spelled differently: both come from
    # the server, so both carry the key and they are one home even before Plugins is opened
    got = _run("""
        ST = { accounts: [{ name: 'work', dir: 'C:\\\\Users\\\\X\\\\.claude-work', key: 'c:\\\\users\\\\x\\\\.claude-work' }],
               harnesses: [], launch_targets: [], recent: [] };
        SESS = [{ cfgdir: 'c:/users/x/.claude-work', cfgdir_key: 'c:\\\\users\\\\x\\\\.claude-work' }];
        return { same: sameAcct('C:\\\\Users\\\\X\\\\.claude-work', 'c:/users/x/.claude-work') };
    """)
    assert got['same'] is True
