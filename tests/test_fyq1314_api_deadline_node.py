"""pv20-fyq1314 (P24 fix, T-2653 F1): api() in app.js resolves a 5 min deadline abort that
fires before headers arrive to the same _failed answer as other network failures, so
callers without a catch do not fail silently. A caller's own abort still rejects.
Same node harness style as test_fyq1232_update_bar_node.py.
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
const timers = [];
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
  // the request never answers: it rejects only when its signal aborts, as a real fetch does
  fetch: (url, init) => new Promise((res, rej) =>
    init.signal.addEventListener('abort', () => rej(new Error('The operation was aborted.')))),
};
ctx.window = ctx;
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(APP, 'utf8'), ctx);
(async () => {
  let p;
  if (scenario.case === 'deadline') {
    p = vm.runInContext('api("/api/x")', ctx);
    timers.filter(t => t.ms === 300000).pop().fn();
  } else {
    const c = new AbortController();
    ctx.sig = c.signal;
    p = vm.runInContext('api("/api/x", {signal: sig})', ctx);
    c.abort();
  }
  try {
    const got = await p;
    process.stdout.write(JSON.stringify({ resolved: true, failed: !!got._failed, error: got.error || '' }));
  } catch (e) {
    process.stdout.write(JSON.stringify({ resolved: false, message: String(e && e.message) }));
  }
})();
"""


def _run(case):
    proc = subprocess.run(['node', '-', APP_JS, json.dumps({'case': case})], input=_HARNESS,
                          capture_output=True, text=True, timeout=60, encoding='utf-8')
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


@NEEDS_NODE
@pytest.mark.xfail(strict=True, reason='OWNER: a 5 min deadline abort rejects api() '
                   '(pinned by test_fyq1283_p24_gui_exit_and_api_deadline); recommend mapping it to '
                   '{_failed:true, error:"timed out after 5 min"} in api()')
def test_deadline_abort_before_headers_resolves_to_the_failed_answer():
    got = _run('deadline')
    assert got == {'resolved': True, 'failed': True, 'error': 'timed out after 5 min'}


@NEEDS_NODE
def test_callers_own_abort_still_rejects():
    got = _run('caller')
    assert got['resolved'] is False
