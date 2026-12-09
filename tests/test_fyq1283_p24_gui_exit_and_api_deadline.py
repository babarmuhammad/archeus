"""pv20-fyq1283 (P24 fix): two GUI start-up gaps.

1. `archeus --gui` exits 0 even when run_gui() returns 1 on a bind failure:
   main.run() dropped the return value, and the console entry (cli.run) did
   not pass it on either. The exit code must reach the process.
2. app.js api() had no deadline, so a hung local server left the GUI waiting
   forever (triage-qwen-r62-b R20). A request now aborts after 30 s and
   rejects like a network error; long-wait callers opt out with noDeadline.
"""
import json
import os
import shutil
import subprocess
import sys

import pytest

from claude_sessions import cli, config, gui, main as main_mod, migrate, models, rotate, skills, versions

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP_JS = os.path.join(ROOT, 'claude_sessions', 'web', 'app.js')

NEEDS_NODE = pytest.mark.skipif(shutil.which('node') is None, reason='node not available')


@pytest.fixture
def start(monkeypatch, tmp_path):
    root = tmp_path / 'home'
    root.mkdir()
    for var in ('HOME', 'USERPROFILE', 'CLAUDE_CONFIG_DIR', 'LOCALAPPDATA', 'APPDATA',
                'ARCHEUS_HOME'):
        monkeypatch.setenv(var, str(root))
    monkeypatch.setattr(config, 'settings_file', str(root / 'archeus.json'))
    monkeypatch.setattr(main_mod, 'choice_file', str(root / 'choice.txt'))
    monkeypatch.setattr(main_mod, 'projects_dir', str(root / 'no-projects'))
    monkeypatch.chdir(root)
    monkeypatch.setattr(main_mod.atexit, 'register', lambda *a, **k: None)
    monkeypatch.setattr(os, 'system', lambda cmd: 0)
    monkeypatch.setattr(migrate, 'pending', lambda: False)
    monkeypatch.setattr(migrate, 'repair_commands', lambda *a, **k: None)
    monkeypatch.setattr(migrate, 'sweep', lambda *a, **k: ([], []))
    monkeypatch.setattr(migrate, 'coinstalled_warning', lambda: None)
    monkeypatch.setattr(migrate, 'stale_env_warning', lambda: None)
    monkeypatch.setattr(migrate, 'stale_plugin_warning', lambda *a, **k: None)
    monkeypatch.setattr(rotate, 'ensure_hook', lambda: None)
    monkeypatch.setattr(config, 'migrate_settings', lambda s: (s, False))
    monkeypatch.setattr(skills, 'migrate_library', lambda *a, **k: None)
    monkeypatch.setattr(versions, 'start_background_check', lambda: None)
    monkeypatch.setattr(versions, 'restore_orphans', lambda: None)
    monkeypatch.setattr(versions, 'update_on_quit', lambda: None)
    monkeypatch.setattr(models, 'refresh_in_background', lambda: None)
    monkeypatch.setattr(sys, 'argv', ['archeus', '--gui'])


def test_gui_bind_failure_exit_code_reaches_the_entry_point(monkeypatch, start):
    monkeypatch.setattr(gui, 'run_gui', lambda *a, **k: 1)
    with pytest.raises(SystemExit) as exc:
        cli.run()
    assert exc.value.code == 1


def test_gui_clean_quit_still_returns_normally(monkeypatch, start):
    monkeypatch.setattr(gui, 'run_gui', lambda *a, **k: None)
    assert cli.run() is None


_HARNESS = r"""
const fs = require('fs'), vm = require('vm');
const APP = process.argv.at(-1);
process.on('unhandledRejection', () => {});   // app.js boot code hits DOM stubs we do not model
const anyEl = () => new Proxy(function () {}, {
  get: (t, k) => (k === 'then' ? undefined : k === Symbol.toPrimitive ? () => '' : anyEl()),
  apply: () => anyEl(), set: () => true });
let timers = [], calls = [], mode = 'ok';
const ctx = {
  console, JSON, Math, Date, Promise, Object, Array, Set, Map, String, Number, Boolean,
  Error, TypeError, SyntaxError, Intl, URL, URLSearchParams, encodeURIComponent, decodeURIComponent,
  AbortController,
  performance: { now: () => 0 },
  setTimeout: (fn, ms) => { timers.push({ fn, ms, cleared: false }); return timers.length; },
  clearTimeout: (id) => { if (timers[id - 1]) timers[id - 1].cleared = true; },
  setInterval: () => 0, clearInterval() {}, requestAnimationFrame: () => 0,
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
      if (mode === 'hang') {
        if (init.signal) init.signal.addEventListener('abort', () => reject(new Error('aborted')));
        return;
      }
      resolve({ ok: true, status: 200, json: async () => ({ ok: true }) });
    });
  },
};
ctx.window = ctx;
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(APP, 'utf8'), ctx);
timers = []; calls = [];   // app.js boots by calling api() itself: forget those
mode = 'hang';
const settle = async (p) => { try { await p; return 'resolved'; } catch (e) { return 'rejected'; } };
(async () => {
  const out = {};
  mode = 'hang';
  const p1 = vm.runInContext("api('/api/x')", ctx);
  out.shortArmed = timers.map(t => t.ms);
  timers[0].fn();
  out.shortSettles = await settle(p1);
  out.shortSignalAborted = calls[0].init.signal !== undefined && calls[0].init.signal.aborted;

  timers = []; calls = [];
  const ac = new AbortController();
  ctx.__s = ac.signal;
  const p2 = vm.runInContext("api('/api/dashboard', { signal: __s })", ctx);
  ac.abort();
  out.callerAbortSettles = await settle(p2);

  timers = []; calls = [];
  mode = 'ok';
  await vm.runInContext("api('/api/versions?refresh=1', { noDeadline: true })", ctx);
  out.longArmed = timers.length;
  out.longNoDeadlineKeyLeaked = 'noDeadline' in calls[0].init;
  out.longSignal = calls[0].init.signal === undefined;

  timers = []; calls = [];
  await vm.runInContext("api('/api/x')", ctx);
  out.okTimerCleared = timers.length === 1 && timers[0].cleared === true;

  process.stdout.write(JSON.stringify(out));
})();
"""


@NEEDS_NODE
def test_api_aborts_a_hung_request_after_a_deadline_and_honours_opt_out():
    proc = subprocess.run(['node', '-', APP_JS], input=_HARNESS, capture_output=True,
                          text=True, timeout=60, encoding='utf-8')
    assert proc.returncode == 0, proc.stderr
    out = json.loads(proc.stdout)
    assert out['shortArmed'] == [300000]
    assert out['shortSettles'] == 'rejected'
    assert out['shortSignalAborted'] is True
    assert out['callerAbortSettles'] == 'rejected'
    assert out['longArmed'] == 0
    assert out['longSignal'] is True
    assert out['longNoDeadlineKeyLeaked'] is False
    assert out['okTimerCleared'] is True
