"""Round-52 review probes (card fyq555) for the web JS.

tour.js: an error reply that resolves (403 JSON from the GUI) must not be cached
as an empty tour. motion.js: motion switched off during a live tween must retire
that tween, or the last tween frame overwrites the value written directly.
"""
from test_r53_gui_dom_stub import NEEDS_NODE, _TOUR_HARNESS, _node, _script, WEB
from test_fyq504_rows import _MO_HARNESS


_TOUR_ERROR_HARNESS = r"""
function newTourError() {
  const tour = el(), doc = { documentElement: el(), addEventListener() {}, removeEventListener() {},
    querySelector: s => (s === '#tour' ? tour : el()), querySelectorAll: () => [] };
  let n = 0;
  const ctx = vm.createContext({ console, setTimeout, document: doc, innerWidth: 1200,
    innerHeight: 800, window: {}, localStorage: { getItem: () => null, setItem() {} },
    addEventListener() {}, removeEventListener() {}, PAGE_: 'home', TAB: '', SEC_OF: {},
    $: s => doc.querySelector(s), esc: s => String(s), ic: () => '', go() {}, openTab() {},
    api: async () => {
      n++;
      if (n === 1) return { error: 'missing or bad token' };
      return { steps: [{ title: 'Step one', body: 'Body text', page: 'home' }] };
    },
    toast() {} });
  vm.runInContext(fs.readFileSync(path.join(WEB, 'tour.js'), 'utf8'), ctx);
  return { TOUR: vm.runInContext('TOUR', ctx), calls: () => n };
}
"""


@NEEDS_NODE
def test_tour_error_reply_is_not_cached_as_empty_tour():
    got = _node(_script(_TOUR_HARNESS + _TOUR_ERROR_HARNESS + r"""
const { TOUR, calls } = newTourError();
await TOUR.start('short');
out.first = TOUR.steps.length;
await TOUR.start('short');
out.second = TOUR.steps.length;
out.calls = calls();
"""))
    assert got == {'first': 0, 'second': 1, 'calls': 2}


@NEEDS_NODE
def test_motion_off_mid_tween_retires_the_tween():
    got = _node(_script(_MO_HARNESS + r"""
const { MO, rafs, run } = newMO();
const el = { isConnected: true, textContent: '', classList: { add() {}, remove() {} } };
const fmt = v => String(Math.round(v));
MO.count(el, 1, fmt);
MO.count(el, 10, fmt);
rafs.shift()(performance.now() + 100);
MO.level = 'off';
MO.count(el, 20, fmt);
run();
out.text = el.textContent;
"""))
    assert got == {'text': '20'}


_TOUR_RACE_HARNESS = r"""
function newTourRace() {
  const tour = el(), doc = { documentElement: el(), addEventListener() {}, removeEventListener() {},
    querySelector: s => (s === '#tour' ? tour : el()), querySelectorAll: () => [] };
  let n = 0;
  const ctx = vm.createContext({ console, setTimeout, document: doc, innerWidth: 1200,
    innerHeight: 800, window: {}, localStorage: { getItem: () => null, setItem() {} },
    addEventListener() {}, removeEventListener() {}, PAGE_: 'home', TAB: '', SEC_OF: {},
    $: s => doc.querySelector(s), esc: s => String(s), ic: () => '', go() {}, openTab() {},
    api: async () => {
      const k = ++n;
      if (k === 1) await new Promise(r => setTimeout(r, 30));
      return { steps: [{ title: 'Step ' + k, body: 'Body text', page: 'home' }] };
    },
    toast() {} });
  vm.runInContext(fs.readFileSync(path.join(WEB, 'tour.js'), 'utf8'), ctx);
  return vm.runInContext('TOUR', ctx);
}
"""


@NEEDS_NODE
def test_fyq1091_two_starts_in_flight_only_the_latest_sets_the_tour():
    got = _node(_script(_TOUR_HARNESS + _TOUR_RACE_HARNESS + r"""
const TOUR = newTourRace();
await Promise.all([TOUR.start('short'), TOUR.start('short')]);
out.title = TOUR.steps[0].title;
out.on = TOUR.on;
"""))
    assert got == {'title': 'Step 2', 'on': True}


_TOUR_NAV_HARNESS = r"""
function newTourNav() {
  const tour = el(), doc = { documentElement: el(), addEventListener() {}, removeEventListener() {},
    querySelector: s => (s === '#tour' ? tour : el()), querySelectorAll: () => [] };
  const calls = [];
  const ctx = vm.createContext({ console, setTimeout, document: doc, innerWidth: 1200,
    innerHeight: 800, window: {}, localStorage: { getItem: () => null, setItem() {} },
    addEventListener() {}, removeEventListener() {}, PAGE_: 'home', TAB: '', SEC_OF: {},
    $: s => doc.querySelector(s), esc: s => String(s), ic: () => '',
    go: p => calls.push('go:' + p), openTab: t => calls.push('tab:' + t),
    api: async () => ({}), toast() {} });
  vm.runInContext(fs.readFileSync(path.join(WEB, 'tour.js'), 'utf8'), ctx);
  const TOUR = vm.runInContext('TOUR', ctx);
  TOUR.steps = [{ title: 'Step one', body: 'Body text', page: 'settings' }];
  TOUR.i = 0; TOUR.on = false;
  return { TOUR, calls };
}
"""


@NEEDS_NODE
def test_fyq1091_a_stopped_tour_does_not_navigate():
    got = _node(_script(_TOUR_HARNESS + _TOUR_NAV_HARNESS + r"""
const { TOUR, calls } = newTourNav();
await TOUR.show();
out.calls = calls;
"""))
    assert got == {'calls': []}


@NEEDS_NODE
def test_fyq1096_f9_a_tour_skipped_during_its_fetch_stays_closed():
    got = _node(_script(_TOUR_HARNESS + _TOUR_RACE_HARNESS + r"""
const TOUR = newTourRace();
const pending = TOUR.start('short');
TOUR.stop();
await pending;
out.on = TOUR.on;
"""))
    assert got == {'on': False}
