"""pv20-fyq1280 (R18, T-9425 #3): pePoll must keep its chain alive while the tab is
hidden. It used to return before scheduling, and visibilitychange does not restart it,
so the plan-job banner stalled after a hide. jobPoll reschedules when hidden; pePoll
does the same. Node harness in the style of test_fyq1232_update_bar_node.py.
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
  performance: { now: () => 0 },
  setTimeout: (fn, ms) => { timers.push(ms); return timers.length; },
  clearTimeout() {}, setInterval: () => 0, clearInterval() {}, requestAnimationFrame: () => 0,
  localStorage: { getItem: () => null, setItem() {}, removeItem() {} },
  location: { search: '', href: '', pathname: '/' },
  ResizeObserver: class { observe() {} unobserve() {} disconnect() {} },
  MutationObserver: class { observe() {} disconnect() {} },
  addEventListener() {}, removeEventListener() {},
  document: { hidden: scenario.hidden, querySelectorAll: () => [], addEventListener() {},
    getElementById: () => null, querySelector: () => anyEl(), createElement: () => anyEl(),
    body: anyEl(), documentElement: anyEl() },
  fetch: async () => ({ ok: true, status: 200, json: async () => ({}) }),
};
ctx.window = ctx;
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(APP, 'utf8'), ctx);
vm.runInContext(`PE.jid = 'job-1'; _VIS = true; pePoll();`, ctx);
process.stdout.write(JSON.stringify({ timers }));
"""


def _poll_timers(hidden):
    scenario = {'hidden': hidden}
    proc = subprocess.run(['node', '-', APP_JS, json.dumps(scenario)], input=_HARNESS,
                          capture_output=True, text=True, timeout=60, encoding='utf-8')
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)['timers']


@NEEDS_NODE
def test_pepoll_reschedules_itself_while_the_tab_is_hidden():
    assert _poll_timers(hidden=True) == [800]


@NEEDS_NODE
def test_pepoll_visible_tab_still_polls_the_job():
    # a visible tab starts the api fetch, which is async, so no timer is armed synchronously
    assert _poll_timers(hidden=False) == []
