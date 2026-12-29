"""Round-56 row probes for the web JS (owner card fyq504).

motion.js: a job that throws mid-tween must not leave count() retargeting a dead
job. tour.js: a failed /api/tour fetch must not be cached as an empty tour.
flow.js: a cancelled pointer must release the canvas drag latch.

Node probes reuse the vm harness of test_r53_gui_dom_stub; the flow probe is a
source-shape check, as in test_flowgraph.py, because flow.js needs the whole page.
"""
import io
import os
import re

from test_r53_gui_dom_stub import NEEDS_NODE, _TOUR_HARNESS, _node, _script, WEB


_MO_HARNESS = r"""
function newMO() {
  const rafs = [];
  const ctx = vm.createContext({ console, performance, matchMedia: () => ({ matches: false }),
    setTimeout, clearTimeout,
    requestAnimationFrame: cb => { rafs.push(cb); return rafs.length; },
    cancelAnimationFrame() {},
    document: { hidden: false, addEventListener() {}, documentElement: { classList: { contains: () => false } } },
    window: {} });
  vm.runInContext(fs.readFileSync(path.join(WEB, 'motion.js'), 'utf8'), ctx);
  const MO = vm.runInContext('MO', ctx);
  let T = performance.now();
  const run = () => { for (let k = 0; k < 50; k++) { const cb = rafs.shift(); if (!cb) break; cb(T += 100); } };
  return { MO, rafs, run };
}
"""


@NEEDS_NODE
def test_count_resumes_after_a_tween_job_throws():
    got = _node(_script(_MO_HARNESS + r"""
const { MO, run } = newMO();
const el = { isConnected: true, textContent: '', classList: { add() {}, remove() {} } };
let boom = false;
const fmt = v => { if (boom) throw new Error('fmt'); return String(Math.round(v)); };
MO.count(el, 1, fmt);
MO.count(el, 10, fmt);
boom = true; run();
boom = false;
MO.count(el, 20, fmt);
run();
out.text = el.textContent;
"""))
    assert got == {'text': '20'}


_TOUR_FETCH_HARNESS = r"""
function newTourFlaky() {
  const tour = el(), doc = { documentElement: el(), addEventListener() {}, removeEventListener() {},
    querySelector: s => (s === '#tour' ? tour : el()), querySelectorAll: () => [] };
  let n = 0;
  const ctx = vm.createContext({ console, setTimeout, document: doc, innerWidth: 1200,
    innerHeight: 800, window: {}, localStorage: { getItem: () => null, setItem() {} },
    addEventListener() {}, removeEventListener() {}, PAGE_: 'home', TAB: '', SEC_OF: {},
    $: s => doc.querySelector(s), esc: s => String(s), ic: () => '', go() {}, openTab() {},
    api: async () => {
      n++;
      if (n === 1) throw new Error('offline');
      return { steps: [{ title: 'Step one', body: 'Body text', page: 'home' }] };
    },
    toast() {} });
  vm.runInContext(fs.readFileSync(path.join(WEB, 'tour.js'), 'utf8'), ctx);
  return { TOUR: vm.runInContext('TOUR', ctx), tour, calls: () => n };
}
"""


@NEEDS_NODE
def test_tour_loads_after_an_earlier_fetch_failed():
    got = _node(_script(_TOUR_HARNESS + _TOUR_FETCH_HARNESS + r"""
const { TOUR, calls } = newTourFlaky();
await TOUR.start('short');
out.first = TOUR.steps.length;
await TOUR.start('short');
out.second = TOUR.steps.length;
out.calls = calls();
"""))
    assert got == {'first': 0, 'second': 1, 'calls': 2}


def test_flow_drag_latch_is_released_on_pointercancel():
    with io.open(os.path.join(WEB, 'flow.js'), encoding='utf-8') as f:
        js = f.read()
    assert re.search(r"'pointercancel'[^;]*=>\s*\{[^}]*down\s*=\s*null", js, re.S), \
        'a cancelled pointer must clear the drag state, or hover keeps panning'
