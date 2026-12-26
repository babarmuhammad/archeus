"""pv20-fyq1365 (P24 fix, triage-qwen-r66-1350 rows F1-F10): GUI client deadlines, failed
version reads, Plugins error text and the bind-failure messages.

Node harness in the style of test_fyq1325_app_js_long_waits_and_read_failed.py.
The two OWNER pins are strict xfails: they assert the behaviour the triage row asks
for, which the pinned tests of fyq1283 and fyq1325 forbid until the owner decides.
"""
import json
import os
import shutil
import subprocess
import sys
from unittest import mock

import pytest

from claude_sessions import gui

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
let calls = [];
const shells = [], toasts = [];
const R = sc.responses || {};
const ctx = {
  console, JSON, Math, Date, Promise, Object, Array, Set, Map, String, Number, Boolean,
  Error, TypeError, SyntaxError, Intl, URL, URLSearchParams, encodeURIComponent, decodeURIComponent,
  AbortController, performance: { now: () => 0 },
  setTimeout: () => 0, clearTimeout() {}, setInterval: () => 0, clearInterval() {},
  requestAnimationFrame: () => 0,
  localStorage: { getItem: () => null, setItem() {}, removeItem() {} },
  location: { search: '', href: '', pathname: '/' },
  ResizeObserver: class { observe() {} unobserve() {} disconnect() {} },
  MutationObserver: class { observe() {} disconnect() {} },
  addEventListener() {}, removeEventListener() {},
  document: { hidden: false, querySelectorAll: () => [], addEventListener() {}, getElementById: () => null,
    querySelector: () => anyEl(), createElement: () => anyEl(), body: anyEl(), documentElement: anyEl() },
  fetch: (url, init) => {
    calls.push({ url, signal: init.signal !== undefined });
    const r = R[url.split('?')[0]] || { status: 200, body: { ok: true } };
    if (r.reject) {
      return Promise.reject(Object.assign(new Error(r.reject.message), { name: r.reject.name || 'Error' }));
    }
    return Promise.resolve({ ok: (r.status || 200) < 400, status: r.status || 200,
      json: async () => r.body });
  },
};
ctx.window = ctx;
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(APP, 'utf8'), ctx);
(async () => {
  await new Promise((r) => setImmediate(r));   // let app.js boot finish its own calls
  calls = []; shells.length = 0; toasts.length = 0;
  ctx.shell = (nav, html) => { shells.push(String(html)); };
  ctx.toast = (msg, kind) => { toasts.push([String(msg), kind]); };
  if (sc.setup) vm.runInContext(sc.setup, ctx);
  let outcome = 'resolved';
  try { await vm.runInContext(sc.run, ctx); } catch (e) { outcome = 'rejected'; }
  let ver = null;
  try { ver = vm.runInContext('VER', ctx); } catch (e) { ver = 'unset'; }
  process.stdout.write(JSON.stringify({
    outcome, calls, shells: shells.slice(), toasts: toasts.slice(),
    ver: JSON.stringify(ver),
  }));
})();
"""

_STUBBED_RENDER = 'drawVersionCards = async () => {}; drawPage = () => {};'


def _run(scenario):
    node = shutil.which('node')
    proc = subprocess.run([node, '-e', _HARNESS, APP_JS, json.dumps(scenario)],
                          capture_output=True, text=True, timeout=60, encoding='utf-8')
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


def _signal(out, prefix):
    return [c['signal'] for c in out['calls'] if c['url'].startswith(prefix)]


@NEEDS_NODE
def test_plugins_versions_read_has_a_request_deadline():
    out = _run({'run': "pgPlugins(NAV_ID)"})
    assert _signal(out, '/api/versions') == [True]


@NEEDS_NODE
def test_harness_doctor_read_has_a_request_deadline():
    out = _run({
        'setup': "ST = { harnesses: [{ id: 'codex', label: 'Codex', available: true }] };",
        'run': 'drawVersionCards(false)',
    })
    assert _signal(out, '/api/harness/doctor') == [True]


@NEEDS_NODE
def test_failed_versions_http_answer_is_not_stored_as_the_version_answer():
    out = _run({
        'responses': {'/api/versions': {'status': 500, 'body': {'error': 'boom'}}},
        'setup': "ST = { harnesses: [] }; VER = { kept: 1 };",
        'run': 'drawVersionCards(false)',
    })
    assert out['outcome'] == 'resolved'
    assert out['ver'] == '{"kept":1}'


@NEEDS_NODE
def test_verck_keeps_the_previous_answer_and_toasts_the_server_error():
    out = _run({
        'responses': {'/api/versions': {'status': 500, 'body': {'error': 'boom'}}},
        'setup': "ST = { harnesses: [] }; VER = { kept: 1 }; " + _STUBBED_RENDER,
        'run': 'verCheck()',
    })
    assert out['outcome'] == 'resolved'
    assert out['ver'] == '{"kept":1}'
    assert out['toasts'] == [['boom', 'err']]


@NEEDS_NODE
def test_verck_network_failure_does_not_throw_and_toasts_it():
    out = _run({
        'responses': {'/api/versions': {'reject': {'message': 'ECONNREFUSED'}}},
        'setup': "ST = { harnesses: [] }; VER = { kept: 1 }; " + _STUBBED_RENDER,
        'run': 'verCheck()',
    })
    assert out['outcome'] == 'resolved'
    assert out['ver'] == '{"kept":1}'
    assert out['toasts'] and out['toasts'][0][1] == 'err'


@NEEDS_NODE
def test_plugins_throw_names_the_error_instead_of_no_answer():
    out = _run({
        'responses': {'/api/plugins': {'reject': {'message': 'ECONNREFUSED'}}},
        'run': 'pgPlugins(NAV_ID)',
    })
    assert len(out['shells']) == 1
    assert 'ECONNREFUSED' in out['shells'][0]
    assert 'no answer from the local server' not in out['shells'][0]


@NEEDS_NODE
def test_plugins_timeout_still_says_no_answer():
    out = _run({
        'responses': {'/api/plugins': {'reject': {'name': 'AbortError', 'message': 'aborted'}}},
        'run': 'pgPlugins(NAV_ID)',
    })
    assert 'no answer from the local server' in out['shells'][0]


@NEEDS_NODE
def test_plugins_http_error_shows_the_server_error():
    out = _run({
        'responses': {'/api/plugins': {'status': 500, 'body': {'error': 'boom'}}},
        'run': 'pgPlugins(NAV_ID)',
    })
    assert 'Could not read it: boom' in out['shells'][0]


@NEEDS_NODE
def test_plugins_failure_card_has_no_save_button():
    out = _run({
        'responses': {'/api/plugins': {'reject': {'message': 'ECONNREFUSED'}}},
        'run': 'pgPlugins(NAV_ID)',
    })
    assert 'Could not read it' in out['shells'][0]
    assert 'Save' not in out['shells'][0]


@NEEDS_NODE
@pytest.mark.xfail(strict=True, reason=(
    'OWNER: post() has no request deadline, pinned by test_fyq1325 and fyq1283. '
    'Recommendation: a write gets API_DEADLINE_MS, long server jobs keep noDeadline.'))
def test_owner_post_write_has_a_request_deadline():
    out = _run({'run': "post('/api/launch', { name: 'x' })"})
    assert _signal(out, '/api/launch') == [True]


@NEEDS_NODE
@pytest.mark.xfail(strict=True, reason=(
    'OWNER: drawVersionCards() waits on /api/versions with noDeadline, pinned by '
    'test_fyq1325. Recommendation: drop noDeadline there, the server budget is bounded.'))
def test_owner_drawversioncards_versions_read_has_a_request_deadline():
    out = _run({
        'setup': "ST = { harnesses: [] }; VER = { kept: 1 };",
        'run': 'drawVersionCards(false)',
    })
    assert _signal(out, '/api/versions') == [True]


@pytest.fixture
def quiet(monkeypatch):
    class _Log:
        def __init__(self):
            self.errors = []

        def error(self, msg, *args):
            self.errors.append(msg % args)

        def exception(self, msg, *args):
            self.errors.append(msg)

        def warning(self, *args):
            pass

    log = _Log()
    monkeypatch.setattr(gui._c, 'log', log)
    monkeypatch.setattr('claude_sessions.gui_api.start_auto_memory_scheduler', lambda: None)
    return log


@pytest.fixture
def qt_stubs(monkeypatch):
    for name in ('PySide6', 'PySide6.QtWidgets', 'PySide6.QtWebEngineWidgets',
                 'PySide6.QtGui', 'PySide6.QtCore'):
        monkeypatch.setitem(sys.modules, name, mock.MagicMock())


def _no_port(binds):
    def make(port=0):
        binds.append(port)
        raise OSError('no free port')
    return make


def test_bind_failure_also_reaches_stdout_when_stderr_is_missing(quiet, monkeypatch, capsys):
    monkeypatch.setattr(sys, 'stderr', None)
    gui._bind_failed(OSError('no free port'))
    assert 'cannot bind a local port: no free port' in capsys.readouterr().out


def test_auto_shell_bind_failure_falls_through_to_the_browser_server(
        quiet, qt_stubs, monkeypatch, capsys):
    binds = []
    monkeypatch.setattr(gui, 'make_server', _no_port(binds))
    assert gui._serve_gui('auto', False) == 1
    assert len(binds) == 2
    assert capsys.readouterr().err.count('cannot bind a local port') == 1


@NEEDS_NODE
def test_plugins_failed_versions_read_keeps_the_last_good_version():
    out = _run({
        'responses': {'/api/versions': {'reject': {'message': 'ECONNREFUSED'}}},
        'setup': 'VER = { claude: { latest: "1.0" } };',
        'run': 'pgPlugins(NAV_ID)',
    })
    assert out['ver'] == '{"claude":{"latest":"1.0"}}'
