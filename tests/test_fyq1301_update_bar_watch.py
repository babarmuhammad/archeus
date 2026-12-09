"""pv20-fyq1301 (triage-qwen-r62-a #5, #6, F2): the update bar stops polling once its
job banner is a failure, re-checks busy after the versions fetch, and the restart
guard refuses new jobs from the moment it is taken until the process exits.
Node harness in the style of test_fyq1232_update_bar_node.py; fakes only, no
restart, no pip, no network.
"""
import json
import os
import shutil
import subprocess
import time

import pytest

from claude_sessions import config as config_mod
from claude_sessions import gui_api
from claude_sessions import notify
from claude_sessions import versions as v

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
const hasClasses = (html, sel) => {
  const want = sel.split('.').filter(Boolean);
  return [...html.matchAll(/class="([^"]*)"/g)].some(m => want.every(c => m[1].split(/\s+/).includes(c)));
};
const timers = [];
const bar = { _html: scenario.bar_html || '', style: { display: scenario.display || 'none' },
  get innerHTML() { return this._html; }, set innerHTML(v) { this._html = v; },
  querySelector(sel) { return hasClasses(this._html, sel) ? {} : null; } };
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
  document: { hidden: false, querySelectorAll: () => [], addEventListener() {}, getElementById: () => null,
    querySelector: (s) => (s === '#updbar' ? bar : anyEl()), createElement: () => anyEl(),
    body: anyEl(), documentElement: anyEl() },
  fetch: async (url) => {
    // only the versions read answers: the boot chain fails at its first await, so no boot timer is armed
    if (!String(url).includes('/api/versions')) throw new Error('no boot');
    if (scenario.during) { bar._html = scenario.during; bar.style.display = 'flex'; }
    return { ok: true, status: 200, json: async () => scenario.body };
  },
};
ctx.window = ctx;
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(APP, 'utf8'), ctx);
(async () => {
  timers.length = 0;
  if (scenario.call === 'watch') {
    await vm.runInContext('updWatch()', ctx);
    process.stdout.write(JSON.stringify({ timers, html: bar._html, display: bar.style.display }));
  } else {
    const state = await vm.runInContext('drawUpdateBar()', ctx);
    process.stdout.write(JSON.stringify({ state, html: bar._html, display: bar.style.display, timers }));
  }
})();
"""

_BASE = {'installed': '1.6.0', 'latest': '1.7.0', 'mode': 'pip', 'current': False,
         'update': True, 'staged': False, 'update_failed': False, 'update_log': ''}
_RUNNING = '<div class="perun beam"><span class="spin"></span><b class="jlbl">Downloading</b></div>'
_FAILED = '<div class="perun err"><b>Downloading archeus failed</b><button class="btn sm">Dismiss</button></div>'


def _run(**scenario):
    scenario.setdefault('body', {'archeus': dict(_BASE)})
    proc = subprocess.run(['node', '-', APP_JS, json.dumps(scenario)], input=_HARNESS,
                          capture_output=True, text=True, timeout=60, encoding='utf-8')
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


@NEEDS_NODE
def test_a_failed_job_banner_stops_the_update_watch():
    # the failed banner is not a job in progress: the watch must not schedule another look
    got = _run(call='watch', display='flex', bar_html=_FAILED)
    assert got['timers'] == []


@NEEDS_NODE
def test_a_running_job_banner_keeps_the_update_watch_polling():
    got = _run(call='watch', display='flex', bar_html=_RUNNING)
    assert got['timers'] == [3000]


@NEEDS_NODE
def test_a_job_started_during_the_versions_fetch_keeps_its_banner():
    got = _run(call='draw', display='none', bar_html='', during=_RUNNING)
    assert got['state'] == 'busy'
    assert 'perun beam' in got['html'] and 'Update now' not in got['html']


@NEEDS_NODE
def test_an_idle_bar_still_offers_the_update():
    got = _run(call='draw', display='none', bar_html='')
    assert got['state'] == 'available'
    assert 'Update now' in got['html']


@pytest.fixture
def home(monkeypatch, tmp_path):
    monkeypatch.setattr(config_mod, 'config_dir', str(tmp_path / 'home'))
    monkeypatch.setattr(notify, 'job_finished', lambda *a, **k: None)
    monkeypatch.setattr(v, 'self_install_mode', lambda: 'pip')
    monkeypatch.setattr(v, 'self_installed', lambda: '1.6.0')
    monkeypatch.setattr(gui_api, '_RESTART_PENDING', False, raising=False)
    return tmp_path / 'home'


def _wait(jid):
    for _ in range(1000):
        job = gui_api._job(jid)
        if job['status'] not in ('running', 'awaiting'):
            return job
        time.sleep(0.01)
    raise AssertionError('the archeus_update job did not finish')


def test_a_job_started_inside_the_restart_is_refused(home, monkeypatch):
    seen = {}

    def fake_update_self(restart=False, defer=False):
        try:
            gui_api.start_job('late job', lambda: None)
            seen['started'] = True
        except gui_api.Conflict:
            seen['started'] = False
        return True, 'restarting'

    monkeypatch.setattr(v, 'update_self', fake_update_self)
    jid = gui_api.api_job_start({}, {'kind': 'archeus_update', 'restart': True})['job']
    assert _wait(jid)['status'] == 'done'
    assert seen == {'started': False}


def test_a_job_started_after_a_successful_restart_is_refused(home, monkeypatch):
    monkeypatch.setattr(v, 'update_self', lambda restart=False, defer=False: (True, 'restarting'))
    jid = gui_api.api_job_start({}, {'kind': 'archeus_update', 'restart': True})['job']
    assert _wait(jid)['status'] == 'done'
    with pytest.raises(gui_api.Conflict):
        gui_api.start_job('late job', lambda: None)


def test_a_failed_restart_releases_the_guard(home, monkeypatch):
    monkeypatch.setattr(v, 'update_self', lambda restart=False, defer=False: (False, 'boom'))
    jid = gui_api.api_job_start({}, {'kind': 'archeus_update', 'restart': True})['job']
    assert _wait(jid)['status'] == 'error'
    later = gui_api.start_job('later job', lambda: None)
    assert _wait(later)['status'] == 'done'
