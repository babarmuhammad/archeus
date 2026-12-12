"""pv20-fyq1588 rows F7, F8 (Qwen T-2772 review, claude_sessions/web/app.js gcRun).

F7: the apply branch writes r.files into innerHTML without escaping.
F8: when accounts were skipped and no file was found, the box still says
    "nothing older than that", which contradicts the skipped lines above it.

Node vm harness in the style of test_fyq1325_app_js_long_waits_and_read_failed.py.
No browser render: the DOM is a two-field stub, so this checks the markup string only.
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
const APP = process.argv.at(-3);
const scenario = JSON.parse(process.argv.at(-2));
const probe = process.argv.at(-1);
process.on('unhandledRejection', () => {});
const anyEl = () => new Proxy(function () {}, {
  get: (t, k) => (k === 'then' ? undefined : k === Symbol.toPrimitive ? () => '' : anyEl()),
  apply: () => anyEl(), set: () => true });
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
  fetch: () => new Promise(() => {}),
};
ctx.window = ctx;
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(APP, 'utf8'), ctx);
(async () => {
  await new Promise((r) => setImmediate(r));
  vm.runInContext(scenario.setup, ctx);
  await vm.runInContext(scenario.run, ctx);
  process.stdout.write(JSON.stringify({ out: vm.runInContext(probe, ctx) }));
})();
"""

_SETUP = """
__out = { innerHTML: '' };
document.querySelector = (s) => (s === '#gcOut' ? __out : { value: '30' });
drawPage = async () => {};
fetch = async () => ({ ok: true, status: 200, json: async () => (%s) });
"""


def _run(payload, run):
    node = shutil.which('node')
    scenario = {'setup': _SETUP % json.dumps(payload), 'run': run}
    proc = subprocess.run([node, '-e', _HARNESS, APP_JS, json.dumps(scenario), '__out.innerHTML'],
                          capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)['out']


@NEEDS_NODE
def test_f8_skipped_accounts_with_no_files_do_not_say_nothing_older(tmp_path):
    html = _run({'ok': True, 'files': 0, 'kept': 0, 'bytes': 0,
                 'accounts': [{'account': 'acc1', 'file': 'ref.json', 'skipped': 'unreadable'}]},
                "gcRun(false)")
    assert 'skipped acc1' in html
    assert 'nothing older than that' not in html


@NEEDS_NODE
def test_f8_no_skips_and_no_files_still_says_nothing_older():
    html = _run({'ok': True, 'files': 0, 'kept': 0, 'bytes': 0, 'accounts': []}, "gcRun(false)")
    assert 'nothing older than that' in html


@NEEDS_NODE
def test_f7_the_apply_result_escapes_the_file_count():
    html = _run({'ok': True, 'files': '<img src=x onerror=1>', 'bytes': 0, 'accounts': []},
                "gcRun(true)")
    assert '<img' not in html
    assert '&lt;img' in html
