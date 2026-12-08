"""pv20-fyq1253 (P24 fix): selfCard in app.js describes the update the way the
update strip does: Update now downloads only, the install runs at restart, Restart
now installs and restarts at once (refused while jobs run). Node harness with a stub
DOM, same style as test_fyq1232_update_bar_node.py.
"""
import json
import os
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP_JS = os.path.join(ROOT, 'claude_sessions', 'web', 'app.js')

NEEDS_NODE = pytest.mark.skipif(shutil.which('node') is None, reason='node not available')

_HARNESS = r"""
const fs = require('fs'), vm = require('vm');
const APP = process.argv.at(-2);
const scenario = JSON.parse(process.argv.at(-1));
process.on('unhandledRejection', () => {});
const anyEl = () => new Proxy(function () {}, {
  get: (t, k) => (k === 'then' ? undefined : k === Symbol.toPrimitive ? () => '' : anyEl()),
  apply: () => anyEl(), set: () => true });
const bar = { innerHTML: '', style: { display: 'none' }, querySelector: () => null };
const ctx = {
  console, JSON, Math, Date, Promise, Object, Array, Set, Map, String, Number, Boolean,
  Error, TypeError, SyntaxError, Intl, URL, URLSearchParams, encodeURIComponent, decodeURIComponent,
  performance: { now: () => 0 }, setTimeout: () => 0, clearTimeout() {}, setInterval: () => 0,
  clearInterval() {}, requestAnimationFrame: () => 0,
  localStorage: { getItem: () => null, setItem() {}, removeItem() {} },
  location: { search: '', href: '', pathname: '/' },
  ResizeObserver: class { observe() {} unobserve() {} disconnect() {} },
  MutationObserver: class { observe() {} disconnect() {} },
  addEventListener() {}, removeEventListener() {},
  document: { hidden: false, querySelectorAll: () => [], addEventListener() {}, getElementById: () => null,
    querySelector: (s) => (s === '#updbar' ? bar : anyEl()), createElement: () => anyEl(),
    body: anyEl(), documentElement: anyEl() },
  fetch: async () => ({ ok: true, status: 200, json: async () => ({}) }),
};
ctx.window = ctx;
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(APP, 'utf8'), ctx);
const html = vm.runInContext('selfCard(' + JSON.stringify(scenario.v) + ')', ctx);
process.stdout.write(JSON.stringify({ html }));
"""


def _card(archeus):
    scenario = {'v': {'archeus': archeus}}
    proc = subprocess.run(['node', '-', APP_JS, json.dumps(scenario)], input=_HARNESS,
                          capture_output=True, text=True, timeout=60, encoding='utf-8')
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)['html']


_BASE = {'installed': '1.6.0', 'latest': '1.7.0', 'mode': 'pip', 'current': False,
         'update': True, 'staged': False}


@NEEDS_NODE
def test_the_card_no_longer_says_the_upgrade_installs_with_archeus_open():
    html = _card(dict(_BASE))
    assert 'installs in the background' not in html
    assert 'Restart now</b> does both at once' not in html
    assert 'Update archeus' not in html
    assert 'Update now' in html and 'Restart now' in html
    assert 'downloads the release only' in html and 'installs when archeus restarts' in html


@NEEDS_NODE
def test_a_downloaded_release_says_restart_installs_it():
    html = _card(dict(_BASE, staged=True))
    assert 'is downloaded and installs when archeus restarts' in html


@NEEDS_NODE
def test_pipx_says_nothing_is_downloaded_and_the_upgrade_runs_at_restart():
    html = _card(dict(_BASE, mode='pipx'))
    assert 'pipx downloads nothing now' in html
    assert 'downloads the release only' not in html
