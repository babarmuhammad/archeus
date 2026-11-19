"""Probes for the round-52 GUI front-end hunt. Each test pins a defect as a
strict xfail; the fix commit removes the marker.

The JS is run in node with the DOM stubbed out, so these only cover pure
logic (the poll bookkeeping, the URL helper, the markup helper). Behaviour
that needs layout or a real browser is not probed here.
"""
import html.parser
import json
import os
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, 'claude_sessions', 'web')

NEEDS_NODE = pytest.mark.skipif(shutil.which('node') is None,
                                reason='node not available')


def _node(script, timeout=60):
    proc = subprocess.run(['node', '-'], input=script, capture_output=True,
                          text=True, timeout=timeout, encoding='utf-8')
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout.strip().splitlines()[-1])


# ── flow.js: the follow poll ─────────────────────────────────────────────────
# tail() has no in-flight guard. setInterval(tail, 1000) fires again while the
# previous request is still open (tail_events re-reads the transcript from the
# start on every call, so a long session can take over a second), and both
# requests carry the same `since=` offset. Each answer appends the same batch.

_FLOW_HARNESS = r"""
const sandbox = {
  console, FLOW: [], COLORS: {}, POLL: '1',
  META: {offset: 0, harness: 'claude', models: [], first: null, capped: false},
  document: {hidden: false, addEventListener() {},
             querySelector: () => stubEl()},
  location: {pathname: '/flow', search: '?k=t&enc=e&sid=s'},
  matchMedia: () => ({matches: false}), devicePixelRatio: 1,
  addEventListener() {}, removeEventListener() {},
  requestAnimationFrame: () => 0, cancelAnimationFrame() {},
  setInterval: () => 0, clearInterval() {},
  setTimeout: () => 0, clearTimeout() {},
  pending: [], result: null,
};
function stubEl() {
  const o = {
    style: {}, classList: {add() {}, remove() {}, toggle() {}},
    addEventListener() {}, setPointerCapture() {}, value: '1', checked: false,
    hidden: false, textContent: '', innerHTML: '', width: 800, height: 400,
    getBoundingClientRect: () => ({left: 0, top: 0, right: 800, bottom: 400,
                                   width: 800, height: 400}),
  };
  o.getContext = () => new Proxy({}, {
    get: (t, p) => (p in t ? t[p] : () => {}),
    set: (t, p, v) => { t[p] = v; return true; },
  });
  return o;
}
sandbox.fetch = url => new Promise(res => sandbox.pending.push({url, res}));
vm.createContext(sandbox);
vm.runInContext(FLOW_SRC + `
(async () => {
  const batch = {events: [{o: 1, t: 100, type: 'tool', name: 'Read'},
                          {o: 2, t: 101, type: 'result', ref: 1}], offset: 2};
  const p1 = tail(), p2 = tail();
  for (const p of pending) p.res({ok: true, json: async () => batch});
  await Promise.all([p1, p2]);
  result = {len: EVS.length, polls: pending.length};
})();
`, sandbox);
(async () => {
  for (let i = 0; i < 200 && !sandbox.result; i++)
    await new Promise(r => setImmediate(r));
  console.log(JSON.stringify(sandbox.result || {len: -1, polls: -1}));
})();
"""


@NEEDS_NODE
@pytest.mark.xfail(strict=True, reason=(
    "flow.js tail() has no in-flight guard: two overlapping follow polls "
    "send the same since= offset, and both answers append the same events, "
    "so EVS ends with 4 entries for a 2-event batch"))
def test_overlapping_follow_polls_do_not_duplicate_events():
    flow = open(os.path.join(WEB, 'flow.js'), encoding='utf-8').read()
    script = ('const vm = require("vm");\n'
              'const FLOW_SRC = ' + json.dumps(flow) + ';\n' + _FLOW_HARNESS)
    got = _node(script)
    assert got['len'] == 2, (
        'a 2-event batch was appended %d times (polls in flight: %d)'
        % (got['len'], got['polls']))


# ── app.js: the Graph tab's inline onclick ───────────────────────────────────
# app.js builds the Graph tab as onclick="window.open('/graph?${qs(...)}',...)".
# qs() uses encodeURIComponent, which does not encode an apostrophe, so a
# project folder with one (l'app) ends the JS string literal inside the
# attribute and the whole handler stops compiling.

_QS_HARNESS = r"""
const m = /function qs\(o\)\{[^\n]*\}/.exec(APP_SRC);
const qs = eval('(' + m[0].replace(/^function qs/, 'function') + ')');
const q = qs({path: "D:\\Lavoro\\l'app", enc: 'abc', k: 'tok'});
let compiles = true, err = '';
try { new vm.Script("window.open('/graph?" + q + "','_blank')"); }
catch (e) { compiles = false; err = String(e); }
console.log(JSON.stringify({q, compiles, err}));
"""


@NEEDS_NODE
@pytest.mark.xfail(strict=True, reason=(
    "app.js qs() leaves an apostrophe unencoded, so the Graph tab onclick "
    "for a project path containing ' is a JS syntax error"))
def test_graph_tab_onclick_compiles_for_apostrophe_in_path():
    app = open(os.path.join(WEB, 'app.js'), encoding='utf-8').read()
    script = ('const vm = require("vm");\n'
              'const APP_SRC = ' + json.dumps(app) + ';\n' + _QS_HARNESS)
    got = _node(script)
    assert "'" not in got['q'], 'qs() left an apostrophe raw: %r' % got['q']
    assert got['compiles'], got['err']


# ── instruments.js: the markup helper ────────────────────────────────────────
# INST.html() writes the key straight into data-k="...". Keys are built from
# user-typed login names ('acct:' + name), so a name with a double quote closes
# the attribute early.

class _Attrs(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.found = None

    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        if self.found is None and 'data-inst' in d:
            self.found = d


@NEEDS_NODE
@pytest.mark.xfail(strict=True, reason=(
    "instruments.js INST.html() puts the key into data-k without escaping, "
    "so a login name containing a double quote splits the attribute"))
def test_instrument_markup_keeps_its_key_intact():
    inst = open(os.path.join(WEB, 'instruments.js'), encoding='utf-8').read()
    key = 'acct:' + 'work"x'
    script = ('const INST_SRC = ' + json.dumps(inst) + ';\n'
              'const window = {};\n'
              'const vm = require("vm");\n'
              'vm.runInNewContext(INST_SRC, {window, console, Math, Object, '
              'Array, String, Number, Set, Map, JSON, parseInt, document: {}, '
              'Date});\n'
              'const out = window.INST.html("ring", ' + json.dumps(key) + ', {});\n'
              'console.log(JSON.stringify({out}));\n')
    got = _node(script)
    p = _Attrs()
    p.feed(got['out'])
    assert p.found is not None, 'no instrument element in %r' % got['out'][:120]
    assert p.found.get('data-k') == key, (
        'data-k became %r, not %r' % (p.found.get('data-k'), key))
