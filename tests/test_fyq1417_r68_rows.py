"""fyq1417 (triage r68 T-2710 F1/F2/F3, T-2712 F2, T-2713 F2/F3): the output read stops at
the stream size taken once at the start of the call and survives the file vanishing; a
restore refuses when its undo snapshot is not recorded; the Plugins page drops another
account's Claude Code versions after a failed read and asks for them without a deadline.
The app.js rows run the real pgPlugins in a node harness with stubbed fetch and DOM.
Temp ARCHEUS_HOME and CLAUDE_CONFIG_DIR only."""
import json
import os
import shutil
import subprocess

import pytest

from archeus.core.domain import entities, ids
from archeus.core.execution import output
from archeus.harnesses import base
from archeus.harnesses.fake import FakeHarness
from archeus.infra.paths import ExecPaths
from claude_sessions import diffview

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP_JS = os.path.join(ROOT, 'claude_sessions', 'web', 'app.js')
NEEDS_NODE = pytest.mark.skipif(shutil.which('node') is None, reason='node not available')


@pytest.fixture(autouse=True)
def _home(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude-config'))


def _write_stream(path, lines, pad=60):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        for i in range(lines):
            f.write('{"type":"stderr","text":"%06d %s"}\n' % (i, 'x' * pad))
    return os.path.getsize(path)


def _output_exe():
    return entities.Execution(id=ids.new_id('execution'), task_id=ids.new_id('task'),
                              mission_id=ids.new_id('mission'), harness_id='fake',
                              pid=os.getpid(), create_time=1.0)


def test_output_read_stops_at_the_size_taken_at_the_start(monkeypatch):
    exe = _output_exe()
    _write_stream(ExecPaths(exe.id).stream, 300, pad=4000)
    # a second stat that says the file grew by 1 TiB must not extend this read
    monkeypatch.setattr(output.os.path, 'getsize', lambda p: 1 << 40)

    class Adapter:
        calls = 0

        def inspect(self, handle, offset):
            Adapter.calls += 1
            assert Adapter.calls <= 20, 'the read ran past the size of the file'
            return base.Snapshot((), offset + base.READ_BUDGET)

    output.read(exe, Adapter())
    assert Adapter.calls <= 20


def test_output_read_survives_the_stream_file_vanishing_after_the_check(monkeypatch):
    exe = _output_exe()
    _write_stream(ExecPaths(exe.id).stream, 3)

    def gone(path):
        raise FileNotFoundError(path)

    monkeypatch.setattr(output.os.path, 'getsize', gone)
    got = output.read(exe, FakeHarness())
    assert got['available'] is True


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='OWNER: truncated is true while a live stream ends in a partial line; '
                          'test_output_reports_truncated_when_the_read_leaves_bytes_behind '
                          '(tests/test_fyq1375_manager_reads.py) pins bytes left behind as truncation. '
                          'Recommendation: report "more to read" as its own field and keep truncated '
                          'for dropped events or bytes')
def test_output_of_a_complete_read_is_not_truncated_by_a_partial_last_line():
    exe = _output_exe()
    path = ExecPaths(exe.id).stream
    _write_stream(path, 3)
    with open(path, 'ab') as f:
        f.write(b'{"type":"stderr","tex')
    got = output.read(exe, FakeHarness())
    assert got['truncated'] is False


def test_restore_is_refused_when_its_undo_snapshot_is_not_recorded(tmp_path, monkeypatch):
    proj = str(tmp_path)
    live = os.path.join(proj, 'CLAUDE.md')
    with open(live, 'w', encoding='utf-8', newline='') as f:
        f.write('live text\n')
    diffview.record(proj, '', 'claude_md', 'old text\n', 'live text\n')
    ts = diffview.versions(proj, '', 'claude_md')[0]['ts']
    monkeypatch.setattr(diffview, 'record', lambda *a: False)

    ok, msg = diffview.restore(proj, '', 'claude_md', ts)

    assert ok is False and 'snapshot' in msg
    with open(live, 'r', encoding='utf-8', newline='') as f:
        assert f.read() == 'live text\n'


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
      seen.push({ hasSignal: !!(init && init.signal) });
      const step = sc.steps[sc.i];
      if (step.fail) return { ok: false, status: 500, json: async () => ({ error: 'down' }) };
      return { ok: true, status: 200, json: async () => step.versions };
    }
    return { ok: true, status: 200, json: async () => ({ accounts: [], can: [] }) };
  },
};
ctx.window = ctx;
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(APP, 'utf8'), ctx);
(async () => {
  const ver = [];
  for (let i = 0; i < sc.steps.length; i++) {
    sc.i = i;
    vm.runInContext(`PLACCT = ${JSON.stringify(sc.steps[i].acct)}`, ctx);
    try { await vm.runInContext('pgPlugins(NAV_ID)', ctx); } catch (e) { /* later render calls are stubbed out */ }
    ver.push(vm.runInContext('JSON.stringify(VER)', ctx));
  }
  process.stdout.write(JSON.stringify({ ver, seen }));
})();
"""


def _plugins_page(steps):
    proc = subprocess.run(['node', '-', APP_JS, json.dumps({'steps': steps})], input=_HARNESS,
                          capture_output=True, text=True, timeout=60, encoding='utf-8')
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


@NEEDS_NODE
def test_a_failed_versions_read_does_not_keep_the_other_accounts_versions():
    got = _plugins_page([{'acct': 'A', 'versions': {'claude': {'latest': '2.0.1'}}},
                         {'acct': 'B', 'fail': True}])
    assert got['ver'][0] != 'null'
    assert got['ver'][1] == 'null'


@NEEDS_NODE
@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='OWNER: pgPlugins asks /api/versions with the default deadline; '
                          'test_plugins_versions_read_has_a_request_deadline '
                          '(tests/test_fyq1365_p24_gui_deadlines_and_messages.py) pins that. '
                          'Recommendation: a slow Claude Code version check is a page-level '
                          'decision, keep the deadline and show "could not check" on expiry')
def test_the_plugins_page_asks_for_versions_without_a_deadline():
    got = _plugins_page([{'acct': 'A', 'versions': {'claude': {'latest': '2.0.1'}}}])
    assert got['seen'] == [{'hasSignal': False}]
