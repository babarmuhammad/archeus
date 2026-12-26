"""pv20-fyq990 (Codex review design-api4, P24): a failed read must not become
editable text. The global CLAUDE.md editor used to render whatever the fetch
wrapper returned, so an HTTP 500 body {"error": ...} showed an empty textarea
and Save then posted '' over the real file. app.js is run in node against a
stub DOM; only the fetch and the editor's render and save paths are real.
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
const posts = [], rendered = [];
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
    querySelector: s => (s === '#gmText' ? null : anyEl()), createElement: () => anyEl(),
    body: anyEl(), documentElement: anyEl() },
  fetch: async (url, opt = {}) => {
    const method = opt.method || 'GET';
    if (method !== 'GET') posts.push({ url, method, body: opt.body || '' });
    const hit = method === 'GET' && url.startsWith('/api/global-claude-md');
    const st = hit ? scenario.status : 200;
    return { ok: st >= 200 && st < 300, status: st,
      json: async () => { if (hit && scenario.body === null) throw new SyntaxError('Unexpected token'); return hit ? scenario.body : {}; } };
  },
  __rendered: rendered,
};
ctx.window = ctx;
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(APP, 'utf8'), ctx);
vm.runInContext("shell = (nav, html) => { __rendered.push(html); return true; }", ctx);
(async () => {
  const out = {};
  out.apiFailed = await vm.runInContext("api('/api/global-claude-md').then(r => r._failed === true, () => false)", ctx);
  try { await vm.runInContext("pgGlobalMd(null)", ctx); } catch (e) { out.renderThrew = true; }
  const html = rendered.join('');
  out.hasEditor = html.includes('id="gmText"');
  out.saveDisabled = /<button[^>]*\bdisabled\b[^>]*>Save<\/button>/.test(html);
  try { await vm.runInContext("gmSave()", ctx); } catch (e) { out.saveThrew = true; }
  out.posts = posts.map(p => p.url);
  out.rendersText = html.includes(scenario.expectText || '\u0000');
  process.stdout.write(JSON.stringify(out));
})();
"""


def _run(status, body, expect_text=None):
    scenario = {'status': status, 'body': body, 'expectText': expect_text}
    proc = subprocess.run(['node', '-', APP_JS, json.dumps(scenario)], input=_HARNESS,
                          capture_output=True, text=True, timeout=60, encoding='utf-8')
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


@NEEDS_NODE
def test_failed_global_md_read_is_not_editable_and_save_is_off():
    got = _run(500, {'error': 'internal error (see archeus log)'})
    assert got['apiFailed'] is True
    assert got['hasEditor'] is False
    assert got['saveDisabled'] is True
    assert got['posts'] == []


@NEEDS_NODE
def test_non_json_failed_read_is_not_editable():
    got = _run(502, None)
    assert got['apiFailed'] is True
    assert got['hasEditor'] is False
    assert got['posts'] == []


@NEEDS_NODE
def test_successful_global_md_read_still_loads_the_text():
    got = _run(200, {'text': 'keep this line', 'path': 'p', 'exists': True, 'accounts': []},
               expect_text='keep this line')
    assert got['apiFailed'] is False
    assert got['hasEditor'] is True
    assert got['saveDisabled'] is False
    assert got['rendersText'] is True
