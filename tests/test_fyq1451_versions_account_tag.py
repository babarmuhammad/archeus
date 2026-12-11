"""fyq1451 (triage-codex-delta39 d39-2): every assignment of the global VER in app.js
carries the account it was read for (VER_ACCT). drawVersionCards and verCheck used to
store another account's versions under the tag the Plugins page still held, so a failed
read on return to that account showed the wrong account's data. The request is made for
the account selected when it starts, and the answer is tagged with that account, not with
whatever is selected when the answer arrives. Node harness in the style of
tests/test_fyq1417_r68_rows.py: the real app.js runs in a vm with a stubbed fetch and DOM."""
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
const sc = JSON.parse(process.argv.at(-1));
process.on('unhandledRejection', () => {});
const anyEl = () => new Proxy(function () {}, {
  get: (t, k) => (k === 'then' ? undefined : k === Symbol.toPrimitive ? () => '' : anyEl()),
  apply: () => anyEl(), set: () => true });
const seen = [];
const ctx = {
  console, JSON, Math, Date, Promise, Object, Array, Set, Map, String, Number, Boolean, Error,
  TypeError, SyntaxError, Intl, URL, URLSearchParams, encodeURIComponent, decodeURIComponent,
  AbortController, performance: { now: () => 0 }, setTimeout: () => 0, clearTimeout() {},
  setInterval: () => 0, clearInterval() {}, requestAnimationFrame: () => 0,
  localStorage: { getItem: () => null, setItem() {}, removeItem() {} },
  location: { search: '', href: '', pathname: '/' },
  ResizeObserver: class { observe() {} unobserve() {} disconnect() {} },
  MutationObserver: class { observe() {} disconnect() {} },
  addEventListener() {}, removeEventListener() {},
  document: { hidden: false, querySelectorAll: () => [], addEventListener() {},
    getElementById: () => null, querySelector: () => anyEl(), createElement: () => anyEl(),
    body: anyEl(), documentElement: anyEl() },
  fetch: async (url, init) => {
    const u = String(url);
    if (u.startsWith('/api/versions')) {
      const step = sc.steps[sc.i];
      seen.push({ url: u });
      if (step.switch_to !== undefined) vm.runInContext(`PLACCT = ${JSON.stringify(step.switch_to)}`, ctx);
      if (step.fail) return { ok: false, status: 500, json: async () => ({ error: 'down' }) };
      return { ok: true, status: 200, json: async () => step.versions };
    }
    return { ok: true, status: 200, json: async () => ({ accounts: [], can: [] }) };
  },
};
ctx.window = ctx;
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(APP, 'utf8'), ctx);
vm.runInContext('ST = { harnesses: [] }', ctx);
(async () => {
  const state = [];
  for (let i = 0; i < sc.steps.length; i++) {
    sc.i = i;
    const s = sc.steps[i];
    vm.runInContext(`PLACCT = ${JSON.stringify(s.acct)}`, ctx);
    try { await vm.runInContext(s.run, ctx); } catch (e) { /* later render calls are stubbed out */ }
    state.push(vm.runInContext('JSON.stringify([VER, VER_ACCT])', ctx));
  }
  process.stdout.write(JSON.stringify({ state, seen }));
})();
"""


def _run_steps(steps):
    proc = subprocess.run(['node', '-', APP_JS, json.dumps({'steps': steps})], input=_HARNESS,
                          capture_output=True, text=True, timeout=60, encoding='utf-8')
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


@NEEDS_NODE
def test_a_failed_read_on_return_does_not_show_the_default_versions_under_the_other_account():
    got = _run_steps([
        {'run': 'pgPlugins({})', 'acct': 'B', 'versions': {'claude': {'latest': 'B-ver'}}},
        {'run': 'drawVersionCards(false)', 'acct': '', 'versions': {'claude': {'latest': 'D-ver'}}},
        {'run': 'pgPlugins({})', 'acct': 'B', 'fail': True},
    ])
    assert json.loads(got['state'][2])[0] is None


@NEEDS_NODE
@pytest.mark.xfail(strict=True, reason='fyq1505 #1 (coordinator deferral): Settings > Updates no longer sends the Plugins page account; this pin expects cfgdir=B')
def test_versions_read_is_tagged_with_the_account_it_was_requested_for():
    got = _run_steps([
        {'run': 'drawVersionCards(false)', 'acct': 'B', 'switch_to': '',
         'versions': {'claude': {'latest': 'B-ver'}}},
    ])
    assert got['seen'] == [{'url': '/api/versions?cfgdir=B'}]
    assert json.loads(got['state'][0])[1] == 'B'
