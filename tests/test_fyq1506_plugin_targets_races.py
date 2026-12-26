"""fyq1506 (triage rows of fyq1505 residual): the plugin mutations read the live
PLACCT at click time or after an await, so a quick account switch sends them to
the account on screen instead of the one the button was drawn for.

Each function takes the account from the row or the click, the way fyq1505 row
#4 fixed pluginUpdate and pluginRemove. Node harness shared with
tests/test_fyq1505_plugins_versions_races.py: the real app.js runs in a vm.
"""
import json
import os
import shutil

import pytest

from test_fyq1505_plugins_versions_races import _run

NEEDS_NODE = pytest.mark.skipif(shutil.which('node') is None, reason='node not available')
HOME_A = '/h/a'
HOME_B = '/h/b'


@NEEDS_NODE
def test_marketplace_update_acts_on_the_account_its_button_was_drawn_for():
    got = _run(f"""
        PLACCT = {json.dumps(HOME_B)};
        const p = mktUpdate({json.dumps(HOME_A)});
        const j = await take('/api/job'); j.ok({{ ok: false }});
        await p;
        return {{ dir: JSON.parse(j.body).cfgdir }};
    """)
    assert got['dir'] == HOME_A


@NEEDS_NODE
def test_marketplace_remove_acts_on_the_account_its_button_was_drawn_for():
    got = _run(f"""
        PLACCT = {json.dumps(HOME_B)};
        askAnswer = [];   // confirmBox: any non-null answer is a yes
        const p = mktRemove('m1', {json.dumps(HOME_A)});
        const r = await take('/api/plugins/marketplace/remove'); r.ok({{ ok: true, message: '' }});
        await p;
        return {{ dir: JSON.parse(r.body).cfgdir }};
    """)
    assert got['dir'] == HOME_A


@NEEDS_NODE
def test_plugin_install_row_acts_on_the_account_its_button_was_drawn_for():
    got = _run(f"""
        PLHID = 'codex'; PLACCT = {json.dumps(HOME_B)};
        const p = pluginInstall('p', 'm', {json.dumps(HOME_A)});
        const r = await take('/api/plugins/install'); r.ok({{ ok: true, message: '' }});
        await p;
        return {{ dir: JSON.parse(r.body).cfgdir }};
    """)
    assert got['dir'] == HOME_A


@NEEDS_NODE
def test_add_marketplace_keeps_the_account_the_dialog_was_opened_on():
    # The account changes while the dialog is open; the add must still name A.
    got = _run(f"""
        PLHID = 'codex'; PLACCT = {json.dumps(HOME_A)}; askAnswer = ['o/r'];
        const p = mktAdd(); PLACCT = {json.dumps(HOME_B)};
        const r = await take('/api/plugins/marketplace/add'); r.ok({{ ok: true, message: '' }});
        await p;
        return {{ dir: JSON.parse(r.body).cfgdir }};
    """)
    assert got['dir'] == HOME_A


@NEEDS_NODE
def test_add_plugin_dialog_installs_into_the_account_it_was_opened_on():
    got = _run(f"""
        PLHID = 'codex'; PLACCT = {json.dumps(HOME_A)}; askAnswer = ['p@m'];
        const p = pluginAdd(); PLACCT = {json.dumps(HOME_B)};
        const r = await take('/api/plugins/install'); r.ok({{ ok: true, message: '' }});
        await p;
        return {{ dir: JSON.parse(r.body).cfgdir }};
    """)
    assert got['dir'] == HOME_A


@NEEDS_NODE
def test_recommendation_add_and_install_both_name_the_account_clicked_on():
    got = _run(f"""
        PLHID = 'codex'; PLACCT = {json.dumps(HOME_A)}; askAnswer = [];
        const p = recInstall({{ registered: false, source: 'o/r', name: 'n', marketplace: 'm' }});
        PLACCT = {json.dumps(HOME_B)};
        const a = await take('/api/plugins/marketplace/add'); a.ok({{ ok: true, message: '' }});
        const i = await take('/api/plugins/install'); i.ok({{ ok: true, message: '' }});
        await p;
        return {{ add: JSON.parse(a.body).cfgdir, install: JSON.parse(i.body).cfgdir }};
    """)
    assert got['add'] == HOME_A
    assert got['install'] == HOME_A


@NEEDS_NODE
def test_install_everywhere_still_sends_scope_all_and_no_account():
    # Guard, not a red row: pluginSpread already names scope all and never reads PLACCT.
    got = _run(f"""
        PLHID = ''; PLACCT = {json.dumps(HOME_B)}; askAnswer = [];
        const p = pluginSpread('n', 'm');
        const r = await take('/api/plugins/install'); r.ok({{ ok: true, message: '' }});
        await p;
        return {{ body: JSON.parse(r.body) }};
    """)
    assert got['body'].get('scope') == 'all'
    assert 'cfgdir' not in got['body']
