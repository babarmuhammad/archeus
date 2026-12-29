"""pv20-fyq1232 (P24 C3): drawUpdateBar in app.js shows the ready strip for a staged
release, the available strip otherwise, and the failed-install note with the update
log. Same node harness style as test_fyq1217_api_error_field.py: app.js runs in node
with a stub DOM and a fake fetch that answers /api/versions.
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
  fetch: async () => ({ ok: true, status: 200, json: async () => scenario.body }),
};
ctx.window = ctx;
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(APP, 'utf8'), ctx);
(async () => {
  const state = await vm.runInContext('drawUpdateBar()', ctx);
  process.stdout.write(JSON.stringify({ state, html: bar.innerHTML, display: bar.style.display }));
})();
"""


def _bar(archeus):
    scenario = {'body': {'archeus': archeus}}
    proc = subprocess.run(['node', '-', APP_JS, json.dumps(scenario)], input=_HARNESS,
                          capture_output=True, text=True, timeout=60, encoding='utf-8')
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


_BASE = {'installed': '1.6.0', 'latest': '1.7.0', 'mode': 'pip', 'current': False,
         'update': True, 'staged': False, 'update_failed': False, 'update_log': ''}


@NEEDS_NODE
def test_a_staged_release_shows_the_ready_strip_with_restart():
    got = _bar(dict(_BASE, staged=True))
    assert got['state'] == 'staged'
    assert 'downloaded' in got['html'] and 'Restart now' in got['html']
    assert 'Update now' not in got['html']


@NEEDS_NODE
def test_an_available_release_not_yet_staged_offers_the_download():
    got = _bar(dict(_BASE))
    assert got['state'] == 'available'
    assert 'Update now' in got['html'] and 'Restart now' not in got['html']


@NEEDS_NODE
def test_a_failed_install_names_the_update_log_and_nothing_else_is_offered():
    got = _bar(dict(_BASE, update=False, update_failed=True, update_log='C:/home/archeus-update.log'))
    assert got['state'] == 'failed'
    assert 'last archeus update failed' in got['html']
    assert 'C:/home/archeus-update.log' in got['html']
    assert got['display'] == 'flex'


@NEEDS_NODE
def test_nothing_to_say_leaves_the_bar_hidden():
    got = _bar(dict(_BASE, update=False))
    assert got['state'] == 'none'
    assert got['html'] == '' and got['display'] == 'none'
