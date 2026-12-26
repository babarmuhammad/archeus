"""fyq1505 (triage-qwen-T-2733-2734 rows #1-#4, #6, #7): the Plugins page and the
Settings > Updates version card race on the account selection and on the one
global VER.

- #4: pgPlugins read the live PLACCT after its await, so a late answer for the
  account that was left rendered over the selected one.
- #2: verCheck and drawVersionCards wrote VER with no sequence guard, and verPick
  offered VER without checking which account it was read for.
- #1: Settings > Updates sent the Plugins page's PLACCT as cfgdir and stamped it.
- #3: '' (the default home) and the default home's absolute dir are the same account,
  but VER_ACCT compared the raw strings, so a good VER was discarded.
- #6: drawVersionCards rendered the failed read instead of the versions it kept.
- #7: a 200 `{}` overwrote VER.

Node harness in the style of tests/test_fyq1451_versions_account_tag.py: the real
app.js runs in a vm with a fetch whose answers the scenario resolves by hand, so
overlapping requests can be answered out of order.
"""
import json
import os
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP_JS = os.path.join(ROOT, 'claude_sessions', 'web', 'app.js')
NEEDS_NODE = pytest.mark.skipif(shutil.which('node') is None, reason='node not available')

DEFAULT_DIR = 'C:\\u\\.claude'   # the default home as the server names it (absolute)
HOME_A = '/h/a'
HOME_B = '/h/b'

_HARNESS = r"""
const fs = require('fs'), vm = require('vm');
const APP = process.argv.at(-2);
const sc = JSON.parse(process.argv.at(-1));
process.on('unhandledRejection', () => {});
const anyEl = () => new Proxy(function () {}, {
  get: (t, k) => (k === 'then' ? undefined : k === Symbol.toPrimitive ? () => '' : anyEl()),
  apply: () => anyEl(), set: () => true });
const ctx = {
  console, JSON, Math, Date, Promise, Object, Array, Set, Map, String, Number, Boolean, Error,
  TypeError, SyntaxError, Intl, URL, URLSearchParams, encodeURIComponent, decodeURIComponent,
  AbortController, performance: { now: () => 0 }, setTimeout: () => 0, clearTimeout() {},
  setInterval: () => 0, clearInterval() {}, requestAnimationFrame: () => 0, setImmediate,
  localStorage: { getItem: () => null, setItem() {}, removeItem() {} },
  location: { search: '', href: '', pathname: '/' },
  ResizeObserver: class { observe() {} unobserve() {} disconnect() {} },
  MutationObserver: class { observe() {} disconnect() {} },
  addEventListener() {}, removeEventListener() {},
  document: { hidden: false, querySelectorAll: () => [], addEventListener() {},
    getElementById: () => null, querySelector: () => anyEl(), createElement: () => anyEl(),
    body: anyEl(), documentElement: anyEl() },
};
const pending = [];
ctx.pending = pending;
ctx.fetch = (url, init) => new Promise((res) => pending.push({
  url: String(url), body: (init && init.body) || '',
  ok: (b) => res({ ok: true, status: 200, json: async () => b }),
  down: () => res({ ok: false, status: 500, json: async () => ({ error: 'down' }) }) }));
ctx.window = ctx;
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(APP, 'utf8'), ctx);
vm.runInContext(`
  ST = { harnesses: [] };
  var shells = [], asked = [], mountOn = false;
  var mount = { innerHTML: '' };
  var take = async (prefix) => {
    for (let i = 0; i < 5000; i++) {
      const k = pending.findIndex(p => p.url.startsWith(prefix));
      if (k >= 0) return pending.splice(k, 1)[0];
      await new Promise(r => setImmediate(r));
    }
    throw new Error('no fetch for ' + prefix);
  };
  document.querySelector = (s) => (mountOn && s === '#verMount' ? mount : null);
  shell = (nav, html) => { shells.push(String(html)); };
  toast = () => {};
  drawPage = async () => {};
  var askAnswer = null;
  ask = (...a) => { asked.push(a); return Promise.resolve(askAnswer); };
`, ctx);
(async () => {
  let out;
  try {
    out = await vm.runInContext('(async () => {' + sc.run + '})()', ctx);
  } catch (e) {
    out = { error: String((e && e.stack) || e) };
  }
  process.stdout.write(JSON.stringify(out === undefined ? null : out));
})();
"""


def _run(body):
    proc = subprocess.run(['node', '-', APP_JS, json.dumps({'run': body})], input=_HARNESS,
                          capture_output=True, text=True, timeout=60, encoding='utf-8')
    assert proc.returncode == 0, proc.stderr
    got = json.loads(proc.stdout)
    assert 'error' not in (got or {}), got
    return got


def _plugins(name, dirs_names):
    accts = [{'name': n, 'dir': d, 'plugins': 0, 'marketplaces': 0} for n, d in dirs_names]
    return {'accounts': accts, 'plugins': [], 'marketplaces': [{'name': name + '-mkt',
            'source': 'github', 'repo': 'x/y', 'on_accounts': []}],
            'recommended': [], 'can': [], 'dir': '', 'readonly': False}


@NEEDS_NODE
def test_a_late_answer_for_the_account_left_is_dropped_not_rendered():
    # #4: A is requested, the chip moves to B, B answers, then A answers late.
    got = _run(f"""
        PLACCT = {json.dumps(HOME_A)};
        const pA = pgPlugins(NAV_ID);
        const a1 = await take('/api/plugins'); const a2 = await take('/api/versions');
        PLACCT = {json.dumps(HOME_B)};
        const pB = pgPlugins(NAV_ID);
        const b1 = await take('/api/plugins'); const b2 = await take('/api/versions');
        b1.ok({json.dumps(_plugins('B', [('A', HOME_A), ('B', HOME_B)]))}); b2.ok({{}});
        await pB;
        a1.ok({json.dumps(_plugins('A', [('A', HOME_A), ('B', HOME_B)]))}); a2.ok({{}});
        await pA;
        return {{ rendered: shells.map(h => h.includes('A-mkt')) }};
    """)
    assert got['rendered'] == [False]


@NEEDS_NODE
def test_overlapping_version_checks_keep_the_newest_answer():
    # #2: the first read is answered after the second one started.
    got = _run("""
        mountOn = false;
        const p1 = verCheck(); const f1 = await take('/api/versions');
        const p2 = verCheck(); const f2 = await take('/api/versions');
        f2.ok({claude: {installed: 'NEW'}}); await p2;
        f1.ok({claude: {installed: 'OLD'}}); await p1;
        return { installed: VER && VER.claude && VER.claude.installed };
    """)
    assert got['installed'] == 'NEW'


@NEEDS_NODE
def test_verpick_offers_versions_only_for_the_default_account_they_were_read_for():
    # #2 (verPick): VER read for another account must not be offered as the list.
    got = _run(f"""
        VER = {{ claude: {{ latest: 'X', versions: ['2.0.1'] }} }}; VER_ACCT = {json.dumps(HOME_B)};
        await verPick(); const other = asked[0][2];
        VER = {{ claude: {{ latest: 'X', versions: ['2.0.1'] }} }}; VER_ACCT = '';
        await verPick(); const dflt = asked[1][2];
        return {{ other, dflt }};
    """)
    assert 'list unavailable' in got['other']
    assert '2.0.1' in got['dflt']


@NEEDS_NODE
def test_settings_versions_read_sends_no_account_dir_from_the_plugins_page():
    # #1: Settings > Updates asks with no cfgdir even when the Plugins page selected B.
    got = _run(f"""
        mountOn = true; PLACCT = {json.dumps(HOME_B)};
        const p = drawVersionCards(false); const f = await take('/api/versions');
        f.url_seen = f.url; f.ok({{ claude: {{ installed: 'C' }} }}); await p;
        return {{ url: f.url, acct: VER_ACCT }};
    """)
    assert got['url'] == '/api/versions'
    assert got['acct'] == ''


@NEEDS_NODE
def test_default_home_dir_and_empty_account_are_the_same_account():
    # #3: VER read by Settings (''), then the Plugins page selects the default home by
    # its absolute dir and the versions read fails. The good VER must stay.
    got = _run(f"""
        mountOn = true; PLACCT = '';
        const p1 = drawVersionCards(false); const f1 = await take('/api/versions');
        f1.ok({{ claude: {{ installed: 'GOOD' }} }}); await p1;
        mountOn = false; PLACCT = {json.dumps(DEFAULT_DIR)};
        const p2 = pgPlugins(NAV_ID);
        const a = await take('/api/plugins'); const b = await take('/api/versions');
        a.ok({json.dumps(dict(_plugins('D', [('default', DEFAULT_DIR), ('B', HOME_B)]), active_dir=DEFAULT_DIR))}); b.down();
        await p2;
        return {{ installed: VER && VER.claude && VER.claude.installed }};
    """)
    assert got['installed'] == 'GOOD'


@NEEDS_NODE
def test_failed_versions_read_keeps_the_shown_versions_on_the_card():
    # #6: a good read, then a failed one: the card still shows the good versions.
    got = _run("""
        mountOn = true; PLACCT = '';
        const p1 = drawVersionCards(false); const f1 = await take('/api/versions');
        f1.ok({ claude: { installed: 'GOOD-1' } }); await p1;
        const before = mount.innerHTML.includes('GOOD-1');
        const p2 = drawVersionCards(false); const f2 = await take('/api/versions');
        f2.down(); await p2;
        return { before, after: mount.innerHTML.includes('GOOD-1') };
    """)
    assert got['before'] is True
    assert got['after'] is True


@NEEDS_NODE
def test_an_empty_versions_answer_does_not_overwrite_the_good_one():
    # #7: a 200 {} after a good read must not replace VER.
    got = _run("""
        mountOn = false; PLACCT = '';
        const p1 = verCheck(); const f1 = await take('/api/versions');
        f1.ok({ claude: { installed: 'GOOD-2' } }); await p1;
        const p2 = verCheck(); const f2 = await take('/api/versions');
        f2.ok({}); await p2;
        return { installed: VER && VER.claude && VER.claude.installed };
    """)
    assert got['installed'] == 'GOOD-2'


@NEEDS_NODE
def test_plugin_update_and_remove_act_on_the_account_the_row_was_drawn_for():
    # #4 at click time: the row was drawn for A, the chip then moved to B. Remove and
    # Update must still name A, the account the row was drawn for.
    got = _run(f"""
        PLACCT = {json.dumps(HOME_B)};
        askAnswer = [];   // confirmBox: any non-null answer is a yes
        const pr = pluginRemove('p@m', {{}}, 'A', {json.dumps(HOME_A)});
        const rm = await take('/api/plugins/remove'); rm.ok({{ ok: true, message: '' }});
        await pr;
        const pu = pluginUpdate('p@m', {json.dumps(HOME_A)});
        const up = await take('/api/job'); up.ok({{ ok: false }});
        await pu;
        return {{ removeDir: JSON.parse(rm.body).cfgdir, updateDir: JSON.parse(up.body).cfgdir }};
    """)
    assert got['removeDir'] == HOME_A
    assert got['updateDir'] == HOME_A
