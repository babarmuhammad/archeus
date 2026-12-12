"""fyq1555 (triage-qwen-T-2755 rows 1, 2, 6, 11 and the row 4 residue): the Plugins page
and the Settings > Updates version cards share one set of globals in claude_sessions/web/app.js.

- row 1: a Plugins chip on a non-default home sets VER_ACCT; the Updates read then fails and
  the three version cards go blank with no message.
- row 2: a Plugins answer that lands after the user navigated away still wrote DEFAULT_HOME,
  ACTIVE_KEY (was CASE_INS, removed by fyq1564), VER, VER_ACCT and PLDATA. The NAV_ID guard must run before any of those writes.
- row 6 (pin): an older complete answer must not replace a newer read's versions. The code and
  its comment already agree, so this test pins the rule and needs no code change.
- row 11: an empty successful versions answer ({}) said 'Check failed'; it must say there is
  nothing to report.
- row 4 residue: a read-only CLI page kept DEFAULT_HOME from another CLI; it must reset it.

Node harness in the style of tests/test_fyq1505_plugins_versions_races.py: the real app.js runs
in a vm and each fetch is answered by hand.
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


def _plugins(name, dirs_names, **extra):
    accts = [{'name': n, 'dir': d, 'plugins': 0, 'marketplaces': 0} for n, d in dirs_names]
    base = {'accounts': accts, 'plugins': [], 'marketplaces': [{'name': name + '-mkt',
            'source': 'github', 'repo': 'x/y', 'on_accounts': []}],
            'recommended': [], 'can': [], 'dir': '', 'readonly': False}
    base.update(extra)
    return base


@NEEDS_NODE
def test_updates_cards_say_why_when_the_read_fails_after_a_plugins_chip_moved_the_version():
    # row 1: the Plugins chip set VER_ACCT to home B; the Updates read for the default home
    # fails. The cards must not go blank silently: they name the failure.
    got = _run(f"""
        mountOn = true; PLACCT = '';
        VER = {{ claude: {{ installed: 'B-VER' }} }}; VER_ACCT = {json.dumps(HOME_B)};
        const p = drawVersionCards(false); const f = await take('/api/versions');
        f.down(); await p;
        return {{ html: mount.innerHTML }};
    """)
    assert 'could not read' in got['html'].lower()
    assert 'B-VER' not in got['html']


@NEEDS_NODE
def test_a_plugins_answer_after_navigation_writes_none_of_the_shared_globals():
    # row 2: the page is left while both reads are in flight. Neither answer may write.
    got = _run(f"""
        PLACCT = ''; mountOn = false;
        const p = pgPlugins(NAV_ID);
        const a = await take('/api/plugins'); const b = await take('/api/versions');
        NAV_ID++;
        a.ok({json.dumps(_plugins('D', [('default', DEFAULT_DIR)], active_dir=DEFAULT_DIR,
                                   case_insensitive=True))});
        b.ok({{ claude: {{ installed: 'LATE' }} }});
        await p;
        return {{ defaultHome: DEFAULT_HOME, activeKey: ACTIVE_KEY, ver: VER, verAcct: VER_ACCT,
                 pldata: PLDATA }};
    """)
    assert got['defaultHome'] == ''
    assert got['activeKey'] == ''
    assert got['ver'] is None
    assert got['verAcct'] == ''
    assert got['pldata'] is None


@NEEDS_NODE
def test_an_older_complete_answer_does_not_replace_a_newer_read():
    # row 6 (pin): the documented rule is "a late answer never overwrites a newer one" (the
    # comment at the VER_SEQ declaration), and pgPlugins implements it. This pins it.
    got = _run(f"""
        PLACCT = ''; mountOn = false;
        const p1 = pgPlugins(NAV_ID);
        const a1 = await take('/api/plugins'); const v1 = await take('/api/versions');
        const p2 = pgPlugins(NAV_ID);
        const a2 = await take('/api/plugins'); const v2 = await take('/api/versions');
        a2.ok({json.dumps(_plugins('N', [('default', DEFAULT_DIR)]))}); v2.ok({{ claude: {{ installed: 'NEW' }} }});
        await p2;
        a1.ok({json.dumps(_plugins('O', [('default', DEFAULT_DIR)]))}); v1.ok({{ claude: {{ installed: 'OLD' }} }});
        await p1;
        return {{ installed: VER && VER.claude && VER.claude.installed }};
    """)
    assert got['installed'] == 'NEW'


@NEEDS_NODE
def test_an_empty_successful_versions_check_says_there_is_nothing_to_report():
    # row 11: a 200 {} is not a failure. The toast must not say 'Check failed'.
    got = _run("""
        const seen = []; toast = (m, k) => seen.push([m, k]);
        const p = verCheck(); const f = await take('/api/versions');
        f.ok({}); await p;
        return { seen };
    """)
    msgs = [m for m, _k in got['seen']]
    assert 'Check failed' not in msgs
    assert any('nothing to report' in m.lower() for m in msgs)


@NEEDS_NODE
def test_a_read_only_page_resets_the_default_home_it_inherits_from_another_cli():
    # row 4 residue: a Claude payload set DEFAULT_HOME; a read-only CLI payload must reset it.
    got = _run(f"""
        PLACCT = ''; mountOn = false;
        const p1 = pgPlugins(NAV_ID);
        const a1 = await take('/api/plugins'); const v1 = await take('/api/versions');
        a1.ok({json.dumps(_plugins('C', [('default', DEFAULT_DIR)], active_dir=DEFAULT_DIR))});
        v1.ok({{}}); await p1;
        const before = DEFAULT_HOME;
        const p2 = pgPlugins(NAV_ID);
        const a2 = await take('/api/plugins'); const v2 = await take('/api/versions');
        a2.ok({json.dumps(dict(_plugins('X', []), readonly=True))}); v2.ok({{}}); await p2;
        return {{ before, after: DEFAULT_HOME }};
    """)
    assert got['before'] == DEFAULT_DIR
    assert got['after'] == ''
