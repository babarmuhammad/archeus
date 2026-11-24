"""Round-53 DOM-stub probes for the GUI front end (owner answer 316).

The web front end is plain JS under claude_sessions/web and runs in the browser.
These tests load the real source files into node's vm with a hand-rolled DOM
stub (only the few members the code under test touches), so the logic is
exercised as shipped. Nothing is installed; node is the only requirement.

Pins document today's behaviour. A defect probe is a strict xfail naming the
defect; the fix removes the marker.
"""
import json
import os
import re
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, 'claude_sessions', 'web')

NEEDS_NODE = pytest.mark.skipif(shutil.which('node') is None,
                                reason='node not available')

_COMMON = r"""
const fs = require('fs'), path = require('path'), vm = require('vm');
const WEB = __WEB__;
const out = {};
"""


def _node(script, timeout=60):
    proc = subprocess.run(['node', '-'], input=script, capture_output=True,
                          text=True, timeout=timeout, encoding='utf-8')
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout.strip().splitlines()[-1])


def _script(body):
    return (_COMMON.replace('__WEB__', json.dumps(WEB)) +
            "(async () => {" + body + "\n})().then(() => console.log(JSON.stringify(out)));\n")


# ── instruments.js: the mount cap ────────────────────────────────────────────
# INST_MAX = 24 is checked against reg.length. reg keeps a gauge until sweep()
# runs, and sweep() only runs from the frame job that wake() registers, never
# from mount(). So gauges whose elements have left the page still hold slots.

_INST_HARNESS = r"""
function newInst() {
  const jobs = [];
  const win = { MO: { frame(fn) { jobs.push(fn); return fn; }, unframe() {}, on: true } };
  const ctx = vm.createContext({ console, window: win,
    document: { hidden: false, querySelectorAll: () => [], addEventListener() {} } });
  ctx.MO = win.MO;
  vm.runInContext(fs.readFileSync(path.join(WEB, 'instruments.js'), 'utf8'), ctx);
  return { INST: vm.runInContext('INST', ctx), jobs };
}
function gauge(connected, k) {
  return { __inst: 0, isConnected: connected, dataset: { inst: 'ring', k },
           querySelector: s => (s === 'canvas' ? {} : null) };
}
function root(list) { return { querySelectorAll: () => list }; }
"""


@NEEDS_NODE
def test_instrument_mount_stops_at_the_24_gauge_cap():
    got = _node(_script(_INST_HARNESS + r"""
const { INST } = newInst();
const live = Array.from({ length: 24 }, (_, i) => gauge(true, 'k' + i));
INST.mount(root(live));
const late = gauge(true, 'late');
INST.mount(root([late]));
out.reg = INST.reg.length;
out.lateMounted = late.__inst;
"""))
    assert got == {'reg': 24, 'lateMounted': 0}


@NEEDS_NODE
def test_instrument_slots_are_freed_by_the_frame_sweep():
    got = _node(_script(_INST_HARNESS + r"""
const { INST, jobs } = newInst();
const old = Array.from({ length: 24 }, (_, i) => gauge(true, 'old' + i));
INST.mount(root(old));
old.forEach(e => { e.isConnected = false; });
INST.set('feed', {});
jobs.forEach(j => j(1));
out.regAfterSweep = INST.reg.length;
const fresh = gauge(true, 'fresh');
INST.mount(root([fresh]));
out.freshMounted = fresh.__inst;
"""))
    assert got == {'regAfterSweep': 0, 'freshMounted': 1}


@NEEDS_NODE
@pytest.mark.xfail(strict=True, reason=(
    'instruments.js mount(): detached gauges keep their reg slots until the '
    'frame job sweeps them, and mount() never sweeps, so after 24 gauges leave '
    'the page a live gauge mounted before the next frame is silently skipped '
    '(INST_MAX counts detached entries)'))
def test_live_gauge_mounts_once_detached_gauges_have_left():
    got = _node(_script(_INST_HARNESS + r"""
const { INST } = newInst();
const old = Array.from({ length: 24 }, (_, i) => gauge(true, 'old' + i));
INST.mount(root(old));
old.forEach(e => { e.isConnected = false; });
const fresh = gauge(true, 'fresh');
INST.mount(root([fresh]));
out.freshMounted = fresh.__inst;
"""))
    assert got == {'freshMounted': 1}


# ── app.js: setRead() / setUnit() lookup ─────────────────────────────────────
# Owner card 316 said these build .iwrap[data-k="..."] selectors that throw on a
# quote. The code in this tree already looks the wrapper up by value
# (iWrapOf: querySelectorAll('.iwrap') then dataset.k ===). The stub below throws
# on any selector other than '.iwrap', so a return to an attribute selector fails.

def _app_lookup_source():
    with open(os.path.join(WEB, 'app.js'), encoding='utf-8') as f:
        text = f.read()
    start = text.index('function iWrapOf(')
    end = text.index('function projectRowHtml(')
    return text[start:end]


@NEEDS_NODE
def test_setread_and_setunit_find_a_key_holding_a_double_quote():
    src = _app_lookup_source()
    assert '[data-k' not in src
    got = _node(_script(r"""
const SRC = __SRC__;
const b = { dataset: { fmt: 'int' }, textContent: '' }, i = { textContent: '' };
const w = { dataset: { k: 'acct:a"b' },
            querySelector: s => (s === '.iread b' ? b : s === '.iread i' ? i : null) };
const other = { dataset: { k: 'acct:plain' }, querySelector: () => null };
const ctx = vm.createContext({ console, MO: { count(el, v) { el.counted = v; } },
  MO_FMT: { int: x => x, pct: x => x },
  document: { querySelectorAll(sel) {
    if (sel !== '.iwrap') throw new SyntaxError('unexpected selector ' + sel);
    return [other, w];
  } } });
vm.runInContext(SRC, ctx);
ctx.setRead('acct:a"b', 7);
ctx.setUnit('acct:a"b', '/3');
ctx.setRead('acct:missing', 1);
out.counted = b.counted;
out.unit = i.textContent;
""".replace('__SRC__', json.dumps(src))))
    assert got == {'counted': 7, 'unit': '/3'}


# ── tour.js: show() after Esc ────────────────────────────────────────────────
# stop() hides #tour. show() awaits a timer, then paint()s without checking
# TOUR.on, so a stop() during that await repaints the card.

_TOUR_HARNESS = r"""
function el(extra) {
  return Object.assign({ hidden: false, innerHTML: '', style: {},
    classList: { add() {}, remove() {}, contains: () => false },
    getBoundingClientRect: () => ({ left: 0, top: 0, right: 0, bottom: 0, width: 0, height: 0 }),
    scrollIntoView() {} }, extra || {});
}
function newTour() {
  const tour = el(), doc = { documentElement: el(), addEventListener() {}, removeEventListener() {},
    querySelector: s => (s === '#tour' ? tour : el()), querySelectorAll: () => [] };
  const ctx = vm.createContext({ console, setTimeout, document: doc, innerWidth: 1200,
    innerHeight: 800, window: {}, localStorage: { getItem: () => null, setItem() {} },
    addEventListener() {}, removeEventListener() {}, PAGE_: 'home', TAB: '', SEC_OF: {},
    $: s => doc.querySelector(s), esc: s => String(s), ic: () => '', go() {}, openTab() {},
    api: async () => ({}), toast() {} });
  vm.runInContext(fs.readFileSync(path.join(WEB, 'tour.js'), 'utf8'), ctx);
  const TOUR = vm.runInContext('TOUR', ctx);
  TOUR.steps = [{ title: 'Step one', body: 'Body text', page: 'home' }];
  TOUR.i = 0; TOUR.on = true; TOUR.which = 'short';
  return { TOUR, tour };
}
"""


@NEEDS_NODE
def test_tour_show_paints_the_card():
    got = _node(_script(_TOUR_HARNESS + r"""
const { TOUR, tour } = newTour();
await TOUR.show();
out.hidden = tour.hidden;
out.hasTitle = tour.innerHTML.includes('Step one');
"""))
    assert got == {'hidden': False, 'hasTitle': True}


@NEEDS_NODE
@pytest.mark.xfail(strict=True, reason=(
    'tour.js show(): the await before paint() is not guarded by TOUR.on, so an '
    'Esc (stop()) during that turn repaints the card after #tour was hidden'))
def test_tour_card_stays_hidden_after_esc_during_show():
    got = _node(_script(_TOUR_HARNESS + r"""
const { TOUR, tour } = newTour();
const pending = TOUR.show();
TOUR.stop(true);
await pending;
await new Promise(r => setTimeout(r, 10));
out.hidden = tour.hidden;
"""))
    assert got == {'hidden': True}


# ── motion.js: MO._loop chains ───────────────────────────────────────────────
# One frame loop is meant to exist. _loop() clears _raf, runs the jobs, then
# assigns a new rAF id. A job that calls MO.frame() during its run makes kick()
# schedule a second callback, and _loop() then overwrites _raf, so both survive.

_MOTION_HARNESS = r"""
function newMO() {
  const rafs = [];
  const ctx = vm.createContext({ console, performance, matchMedia: () => ({ matches: false }),
    requestAnimationFrame: cb => { rafs.push(cb); return rafs.length; },
    cancelAnimationFrame() {},
    document: { hidden: false, addEventListener() {}, documentElement: { classList: { contains: () => false } } },
    window: {} });
  vm.runInContext(fs.readFileSync(path.join(WEB, 'motion.js'), 'utf8'), ctx);
  const MO = vm.runInContext('MO', ctx);
  const pump = () => { const cb = rafs.shift(); if (cb) cb(1000); };
  return { MO, rafs, pump };
}
"""


@NEEDS_NODE
def test_motion_single_job_keeps_one_frame_callback():
    got = _node(_script(_MOTION_HARNESS + r"""
const { MO, rafs, pump } = newMO();
MO.frame(() => true);
pump();
out.pending = rafs.length;
"""))
    assert got == {'pending': 1}


@NEEDS_NODE
@pytest.mark.xfail(strict=True, reason=(
    'motion.js MO._loop: a job that calls MO.frame() during its run leaves two '
    'rAF callbacks alive (kick() schedules one, _loop() overwrites _raf with a '
    'second); latent, no in-tree job does this'))
def test_motion_job_registering_a_job_keeps_one_frame_callback():
    got = _node(_script(_MOTION_HARNESS + r"""
const { MO, rafs, pump } = newMO();
let spawned = false;
MO.frame(() => {
  if (!spawned) { spawned = true; MO.frame(() => true); }
  return true;
});
pump();
out.pending = rafs.length;
"""))
    assert got == {'pending': 1}
