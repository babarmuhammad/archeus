"""pv20-fyq1217 (T-2573 #2, P24 fix): api() in app.js must fail only when the
reply carries a truthy `error`. Several success bodies return {"ok": true,
"error": ""} (gui_api.py), and the old `'error' in obj` test turned them into
_failed, so a successful save looked like a failed one. Same node harness
style as test_fyq990_failed_read.py: app.js runs in node with a stub DOM and
a fake fetch.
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
    querySelector: () => anyEl(), createElement: () => anyEl(), body: anyEl(), documentElement: anyEl() },
  fetch: async () => ({ ok: scenario.ok, status: scenario.status,
    json: async () => scenario.body }),
};
ctx.window = ctx;
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(APP, 'utf8'), ctx);
(async () => {
  const r = await vm.runInContext("api('/api/x')", ctx);
  process.stdout.write(JSON.stringify({ failed: r._failed === true, error: r.error,
    body: Object.fromEntries(Object.entries(r).filter(([k]) => !k.startsWith('_')).map(([k, v]) => [k, v])) }));
})();
"""


def _api(ok, status, body):
    scenario = {'ok': ok, 'status': status, 'body': body}
    proc = subprocess.run(['node', '-', APP_JS, json.dumps(scenario)], input=_HARNESS,
                          capture_output=True, text=True, timeout=60, encoding='utf-8')
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


@NEEDS_NODE
def test_success_body_with_empty_error_field_resolves_to_the_body():
    got = _api(True, 200, {'ok': True, 'error': ''})
    assert got['failed'] is False
    assert got['body'] == {'ok': True, 'error': ''}


@NEEDS_NODE
def test_body_with_truthy_error_still_fails():
    got = _api(True, 200, {'ok': False, 'error': 'boom'})
    assert got['failed'] is True
    assert got['error'] == 'boom'
