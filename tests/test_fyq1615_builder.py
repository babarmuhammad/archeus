"""fyq1615: owner answers Q324 (an unreadable valid_until gets its own reason and a warning),
Q325 (a 200 {} from the versions route is a failure), and the REAL rows of the Qwen review
T-2780 (F6 open-pipe note on exit 0, F7 failed doctor fetch, F8 empty model card,
F9 default home clobbered by a non-Claude plugins answer).

The app.js rows run the real file in a node vm with a stubbed fetch and DOM, in the style of
tests/test_fyq1451_versions_account_tag.py."""
import json
import logging
import os
import shutil
import subprocess
import threading
from types import SimpleNamespace

import pytest

from archeus.core.context import assemble as A
from claude_sessions import events, memory, proc as proc_mod, quota, ui

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP_JS = os.path.join(ROOT, 'claude_sessions', 'web', 'app.js')
NEEDS_NODE = pytest.mark.skipif(shutil.which('node') is None, reason='node not available')


# ── Q324: an unreadable valid_until ──

def _item(**kw):
    base = dict(id='k1', project_id='p', workspace_id='w', type='DECISION', state='CONFIRMED',
                valid_until=None, superseded_by_id=None, supersedes_id=None, source_kind='chat',
                origin='explicit', source_ref=None, title='t', text='x', constraint=None)
    base.update(kw)
    return SimpleNamespace(**base)


def _gather(monkeypatch, item, as_of_at):
    row = SimpleNamespace(entity=item, version=1, created_at='2026-01-01T00:00:00Z')
    monkeypatch.setattr(A.rows, 'where', lambda conn, kind: [row])
    out, excluded = [], []
    A._knowledge(None, 'w', 'p', out, excluded, as_of_at=as_of_at)
    return out, excluded


def test_an_unreadable_validity_end_has_its_own_exclusion_reason(monkeypatch):
    _, excluded = _gather(monkeypatch, _item(valid_until='not a date'), '2026-02-01T00:00:00Z')
    assert excluded[0]['reason'] == 'valid_until unreadable'


def test_an_unreadable_validity_end_logs_a_warning_naming_the_item(monkeypatch, caplog):
    with caplog.at_level(logging.WARNING, logger=A.log.name):
        _gather(monkeypatch, _item(id='k-bad-window', valid_until='not a date'),
                '2026-02-01T00:00:00Z')
    assert any('k-bad-window' in r.getMessage() and r.levelno == logging.WARNING
               for r in caplog.records)


# ── T-2780 F6: the open-pipe note when the child exits 0 ──

class _Pipe:
    def __init__(self, release=None):
        self._release = release

    def read(self):
        if self._release is not None:
            self._release.wait()     # a grandchild holds the pipe: no EOF
        return ''


class _HungExitZero:
    pid = 1
    returncode = 0

    def __init__(self, release):
        self.stdout = _Pipe(release)
        self.stderr = _Pipe()

    def poll(self):
        return self.returncode


def test_run_with_progress_open_pipe_after_exit_zero_records_the_note(monkeypatch):
    release = threading.Event()
    monkeypatch.setattr(subprocess, 'Popen', lambda *a, **k: _HungExitZero(release))
    monkeypatch.setattr(quota, 'preflight', lambda args, env: (env, False))
    monkeypatch.setattr(quota, 'note_failure', lambda *a: None)
    monkeypatch.setattr(events, 'record', lambda *a, **k: None)
    monkeypatch.setattr(ui, 'flush_input', lambda: None)
    monkeypatch.setattr(ui, 'poll_event', lambda: None)
    monkeypatch.setattr(ui.render, 'render_frame', lambda *a, **k: None)
    monkeypatch.setattr(memory, 'last_call_error', None)
    monkeypatch.setattr(proc_mod, 'terminate_tree', lambda *a, **k: None)
    try:
        assert ui.run_with_progress(['claude', '-p'], [], 'x', timeout=60) == (None, False)
    finally:
        release.set()
    assert 'output still open' in memory.last_call_error


# ── T-2780 F7/F8/F9 and Q325: app.js, run in node ──

_HARNESS = r"""
const fs = require('fs'), vm = require('vm');
const APP = process.argv.at(-2);
const sc = JSON.parse(process.argv.at(-1));
process.on('unhandledRejection', () => {});
const toasts = [], hosts = {};
const anyEl = () => new Proxy(function () {}, {
  get: (t, k) => (k === 'then' ? undefined : k === Symbol.toPrimitive ? () => '' : anyEl()),
  apply: () => anyEl(), set: () => true });
const host = (sel) => (hosts[sel] = hosts[sel] || { innerHTML: '', classList: anyEl(),
  addEventListener() {}, appendChild() {}, remove() {}, querySelector: () => anyEl(),
  querySelectorAll: () => [] });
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
    getElementById: () => null, querySelector: (s) => host(s), createElement: () => anyEl(),
    body: anyEl(), documentElement: anyEl() },
  fetch: async (url) => {
    const path = String(url).split('?')[0];
    let body = sc.responses[path];
    if (Array.isArray(body)) body = body.length > 1 ? body.shift() : body[0];
    if (body === undefined) body = {};
    if (body._throw) throw new Error('network down');
    return { ok: true, status: 200, json: async () => body };
  },
  toasts,
};
ctx.window = ctx;
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(APP, 'utf8'), ctx);
vm.runInContext(sc.setup || '', ctx);
vm.runInContext('toast = (m, k) => toasts.push([m, k]);', ctx);
(async () => {
  let result = null, error = null;
  try { result = await vm.runInContext(sc.run, ctx); } catch (e) { error = String(e); }
  await new Promise((r) => setImmediate(r));
  process.stdout.write(JSON.stringify({ result, error, toasts,
    verMount: (hosts['#verMount'] || {}).innerHTML || '' }));
})();
"""


def _js(setup, run, responses):
    proc = subprocess.run(
        ['node', '-', APP_JS, json.dumps({'setup': setup, 'run': run, 'responses': responses})],
        input=_HARNESS, capture_output=True, text=True, timeout=60, encoding='utf-8')
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


@NEEDS_NODE
def test_an_empty_versions_answer_is_a_failure_not_nothing_to_report():
    got = _js('', 'verCheck()', {'/api/versions': {}})
    assert got['toasts'] and got['toasts'][0][1] == 'err'
    assert 'Nothing to report' not in got['toasts'][0][0]


@NEEDS_NODE
def test_a_failed_doctor_fetch_says_could_not_check_not_current():
    got = _js("ST = { harnesses: [{ id: 'codex', label: 'Codex', available: true }] }",
              'drawVersionCards(false)',
              {'/api/versions': {}, '/api/harness/doctor': {'_throw': True}})
    assert 'could not check' in got['verMount']


@NEEDS_NODE
def test_an_empty_versions_answer_shows_no_model_card():
    got = _js('', 'modelCard({})', {})
    assert got['result'] == ''


@NEEDS_NODE
def test_a_non_claude_plugins_answer_keeps_the_claude_default_home():
    got = _js('NAV_ID = 7; PLACCT = "";',
              '(async () => { await pgPlugins(7).catch(() => 0); await pgPlugins(7).catch(() => 0);'
              ' return DEFAULT_HOME; })()',
              {'/api/plugins': [
                  {'active_dir': '/home/claude-cfg', 'active_key': 'k1', 'accounts': [], 'can': []},
                  {'readonly': False, 'accounts': [], 'can': ['install']}],
               '/api/versions': {}})
    assert got['result'] == '/home/claude-cfg'
