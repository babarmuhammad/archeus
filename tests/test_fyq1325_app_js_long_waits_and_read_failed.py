"""pv20-fyq1325 (P24 fix, T-2653 F2, F3, F4): app.js post() opts out of the request
deadline, drawVersionCards() opts out too and keeps VER when its answer is empty, and
pgPlugins() turns a failed /api/plugins read into its readFailed card instead of
dying mid-await. Node harness in the style of test_fyq1283_p24_gui_exit_and_api_deadline.py.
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
let timers = [], calls = [];
const failing = new Set(scenario.reject || []);
const ctx = {
  console, JSON, Math, Date, Promise, Object, Array, Set, Map, String, Number, Boolean,
  Error, TypeError, SyntaxError, Intl, URL, URLSearchParams, encodeURIComponent, decodeURIComponent,
  AbortController, performance: { now: () => 0 },
  setTimeout: (fn, ms) => { timers.push({ fn, ms }); return timers.length; },
  clearTimeout() {}, setInterval: () => 0, clearInterval() {}, requestAnimationFrame: () => 0,
  localStorage: { getItem: () => null, setItem() {}, removeItem() {} },
  location: { search: '', href: '', pathname: '/' },
  ResizeObserver: class { observe() {} unobserve() {} disconnect() {} },
  MutationObserver: class { observe() {} disconnect() {} },
  addEventListener() {}, removeEventListener() {},
  document: { hidden: false, querySelectorAll: () => [], addEventListener() {}, getElementById: () => null,
    querySelector: () => anyEl(), createElement: () => anyEl(), body: anyEl(), documentElement: anyEl() },
  fetch: (url, init) => {
    calls.push({ url, init });
    return new Promise((resolve, reject) => {
      if (failing.has(url.split('?')[0])) { reject(new Error('aborted')); return; }
      resolve({ ok: true, status: 200, json: async () => ({ ok: true, url }) });
    });
  },
};
ctx.window = ctx;
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(APP, 'utf8'), ctx);
const shellCalls = [];
(async () => {
  await new Promise((r) => setImmediate(r));   // let app.js boot finish its own calls
  timers = []; calls = []; shellCalls.length = 0;
  ctx.shell = (nav, html) => { shellCalls.push(String(html)); };
  if (scenario.setup) vm.runInContext(scenario.setup, ctx);
  let outcome = 'resolved';
  try { await vm.runInContext(scenario.run, ctx); } catch (e) { outcome = 'rejected'; }
  process.stdout.write(JSON.stringify({
    outcome,
    calls: calls.map((c) => ({ url: c.url, signal: c.init.signal !== undefined })),
    armed: timers.map((t) => t.ms),
    shell: shellCalls,
    ver: JSON.stringify(vm.runInContext('VER', ctx)),
  }));
})();
"""


def _run(scenario):
    node = shutil.which('node')
    proc = subprocess.run([node, '-e', _HARNESS, APP_JS, json.dumps(scenario)],
                          capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


@NEEDS_NODE
def test_post_is_not_cut_by_the_request_deadline():
    out = _run({'run': "post('/api/launch', { name: 'x' })"})
    assert out['outcome'] == 'resolved'
    assert [c['signal'] for c in out['calls']] == [False]
    assert out['armed'] == []


@NEEDS_NODE
def test_failed_versions_read_keeps_the_previous_version_answer():
    out = _run({
        'reject': ['/api/versions'],
        'setup': 'ST = { harnesses: [] }; VER = { kept: 1 };',
        'run': 'drawVersionCards(false)',
    })
    assert out['outcome'] == 'resolved'
    assert out['ver'] == '{"kept":1}'
    assert [c['signal'] for c in out['calls'] if c['url'].startswith('/api/versions')] == [False]


@NEEDS_NODE
def test_versions_answer_replaces_the_previous_one_when_it_arrives():
    out = _run({
        'setup': 'ST = { harnesses: [] }; VER = { kept: 1 };',
        'run': 'drawVersionCards(false)',
    })
    assert out['outcome'] == 'resolved'
    assert json.loads(out['ver']) == {'ok': True, 'url': '/api/versions'}


@NEEDS_NODE
def test_failed_plugins_read_shows_the_read_failed_card():
    out = _run({'reject': ['/api/plugins'], 'run': 'pgPlugins(NAV_ID)'})
    assert out['outcome'] == 'resolved'
    assert len(out['shell']) == 1
    assert 'Could not read it' in out['shell'][0]
