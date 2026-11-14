// T-1566: the browser host, the park and resume rules, the slow-frame degrade and
// the lost canvas context of the one animation loop (graph/loop.ts 100-185). Every
// browser global is a stub installed per test before loop.ts is loaded (its focus
// flag reads document at import) and restored in afterEach. Frames are driven by
// calling the recorded callbacks with explicit times; no timers, no sleeps.
import { test, beforeEach, afterEach, mock } from 'node:test';
import assert from 'node:assert/strict';
import { MOTIONS } from '../src/state/motion.ts';

type LoopModule = typeof import('../src/graph/loop.ts');
type Fire = () => void;

interface Bus {
  on: (type: string, fn: Fire) => void;
  off: (type: string, fn: Fire) => void;
  fire: (type: string) => void;
}

interface Frame {
  id: number;
  cb: (t: number) => void;
}

interface Env {
  win: Bus;
  doc: Bus;
  docObj: { hidden: boolean; hasFocus: () => boolean; documentElement: { dataset: Record<string, string | undefined> }; addEventListener: (t: string, fn: Fire) => void; removeEventListener: (t: string, fn: Fire) => void };
  frames: Frame[];
  cancelled: number[];
  seq: number;
  focus: boolean;
  prefersReduced: boolean;
}

const MOTION = 'camera-settle';
const MAX_MS = MOTIONS[MOTION].max_ms;

const bus = (): Bus => {
  const map = new Map<string, Set<Fire>>();
  return {
    on: (type, fn) => map.set(type, (map.get(type) ?? new Set<Fire>()).add(fn)),
    off: (type, fn) => {
      map.get(type)?.delete(fn);
    },
    fire: (type) => {
      for (const fn of [...(map.get(type) ?? [])]) fn();
    },
  };
};

const GLOBALS = ['document', 'addEventListener', 'removeEventListener', 'requestAnimationFrame', 'cancelAnimationFrame', 'matchMedia'] as const;
const saved = new Map<string, PropertyDescriptor | undefined>();
let env: Env;

function install(): Env {
  const win = bus();
  const doc = bus();
  const e: Env = {
    win,
    doc,
    docObj: {
      hidden: false,
      hasFocus: () => e.focus,
      documentElement: { dataset: {} },
      addEventListener: (t, fn) => doc.on(t, fn),
      removeEventListener: (t, fn) => doc.off(t, fn),
    },
    frames: [],
    cancelled: [],
    seq: 0,
    focus: true,
    prefersReduced: false,
  };
  for (const k of GLOBALS) saved.set(k, Object.getOwnPropertyDescriptor(globalThis, k));
  Object.assign(globalThis, {
    document: e.docObj,
    addEventListener: (t: string, fn: Fire) => win.on(t, fn),
    removeEventListener: (t: string, fn: Fire) => win.off(t, fn),
    requestAnimationFrame: (cb: (t: number) => void) => {
      const id = ++e.seq;
      e.frames.push({ id, cb });
      return id;
    },
    cancelAnimationFrame: (id: number) => {
      e.cancelled.push(id);
      e.frames = e.frames.filter((f) => f.id !== id);
    },
    matchMedia: () => ({ matches: e.prefersReduced }),
  });
  return e;
}

function uninstall() {
  for (const k of GLOBALS) {
    const d = saved.get(k);
    if (d) Object.defineProperty(globalThis, k, d);
    else delete (globalThis as Record<string, unknown>)[k];
  }
  saved.clear();
}

let instances = 0;
const load = (): Promise<LoopModule> => import(`../src/graph/loop.ts?fresh=${++instances}`) as Promise<LoopModule>;

// a LoopHost the test drives: time, visibility, focus and motion are plain fields
function fakeHost(reduced = false) {
  const st = { t: 0, hidden: false, focused: true, reduced, frames: [] as Frame[], cancelled: [] as number[], seq: 0 };
  const host = {
    raf: (cb: (t: number) => void) => {
      const id = ++st.seq;
      st.frames.push({ id, cb });
      return id;
    },
    caf: (id: number) => {
      st.cancelled.push(id);
      st.frames = st.frames.filter((f) => f.id !== id);
    },
    now: () => st.t,
    hidden: () => st.hidden,
    focused: () => st.focused,
    reduced: () => st.reduced,
  };
  return { host, st };
}

// runs the one pending frame at time t
function step(st: { frames: Frame[] }, t: number): Frame {
  const f = st.frames.shift();
  assert.ok(f, 'a frame is pending');
  f.cb(t);
  return f;
}

beforeEach(() => {
  env = install();
});

afterEach(() => {
  mock.restoreAll();
  uninstall();
});

test('browserHost delegates to the stubbed frame calls, the clock and document.hidden', async () => {
  const { browserHost } = await load();
  mock.method(performance, 'now', () => 42);
  env.docObj.hidden = true;
  const [host, off] = browserHost(() => {});
  const cb = (): void => {};
  const id = host.raf(cb);
  assert.equal(env.frames[0]?.cb, cb);
  assert.equal(env.frames[0]?.id, id);
  host.caf(id);
  assert.deepEqual(env.cancelled, [id]);
  assert.equal(host.now(), 42);
  assert.equal(host.hidden(), true);
  off();
});

test('blur clears focus and wakes, focus sets it and wakes again', async () => {
  const { browserHost } = await load();
  const wake = mock.fn();
  const [host] = browserHost(wake);
  env.win.fire('blur');
  assert.equal(host.focused(), false);
  assert.equal(wake.mock.callCount(), 1);
  env.win.fire('focus');
  assert.equal(host.focused(), true);
  assert.equal(wake.mock.callCount(), 2);
});

test('a visibility change calls wake', async () => {
  const { browserHost } = await load();
  const wake = mock.fn();
  browserHost(wake);
  env.doc.fire('visibilitychange');
  assert.equal(wake.mock.callCount(), 1);
});

test('off removes the blur, focus and visibility listeners', async () => {
  const { browserHost } = await load();
  const wake = mock.fn();
  const [, off] = browserHost(wake);
  off();
  env.win.fire('blur');
  env.win.fire('focus');
  env.doc.fire('visibilitychange');
  assert.equal(wake.mock.callCount(), 0);
});

test('reduced motion comes from the dataset or from the media query, and is off otherwise', async () => {
  const { reducedMotion } = await load();
  assert.equal(reducedMotion(), false);
  env.docObj.documentElement.dataset.motion = 'reduced';
  assert.equal(reducedMotion(), true);
  env.docObj.documentElement.dataset.motion = undefined;
  env.prefersReduced = true;
  assert.equal(reducedMotion(), true);
});

test('under reduced motion animate is refused, and the change draws once', async () => {
  const { Loop } = await load();
  const { host, st } = fakeHost(true);
  let draws = 0;
  const loop = new Loop(host, () => draws++);
  assert.equal(loop.animate(MOTION), false);
  assert.equal(st.frames.length, 1);
  assert.equal(loop.animating, 0);
  step(st, 1);
  assert.equal(draws, 1);
  assert.equal(st.frames.length, 0);
});

test('a frame that runs while the page is hidden parks without drawing', async () => {
  const { Loop } = await load();
  const { host, st } = fakeHost();
  const states: string[] = [];
  let draws = 0;
  const loop = new Loop(host, () => draws++, (s) => states.push(s));
  loop.request();
  st.hidden = true;
  step(st, 1);
  assert.equal(draws, 0);
  assert.equal(loop.state, 'parked');
  assert.deepEqual(states, ['running', 'parked']);
  assert.deepEqual(st.cancelled, []);
});

test('three slow intervals in a row degrade the frames, and the end of the animation restores them', async () => {
  const { Loop, framesSlow } = await load();
  const { host, st } = fakeHost();
  const loop = new Loop(host, () => {});
  loop.animate(MOTION);
  for (const t of [0, 25, 50]) {
    st.t = t;
    step(st, t);
  }
  assert.equal(loop.degraded, false);
  st.t = 75;
  step(st, 75);
  assert.equal(loop.degraded, true);
  assert.equal(framesSlow(), true);
  st.t = MAX_MS + 100;
  step(st, MAX_MS + 100);
  assert.equal(loop.animating, 0);
  assert.equal(loop.degraded, false);
  assert.equal(framesSlow(), false);
  st.t = MAX_MS + 200;
  step(st, MAX_MS + 200);
  assert.equal(loop.state, 'parked');
});

test('a lost canvas parks and cancels its pending frame by id, and regaining it requests a new frame', async () => {
  const { Loop } = await load();
  const { host, st } = fakeHost();
  const loop = new Loop(host, () => {});
  loop.request();
  const pending = st.frames[0]!.id;
  loop.setLost(true);
  assert.deepEqual(st.cancelled, [pending]);
  assert.equal(loop.state, 'parked');
  loop.setLost(false);
  assert.equal(loop.state, 'running');
  assert.deepEqual(st.frames.map((f) => f.id), [pending + 1]);
});

test('a focus flag that missed a focus event after off() stays stale for a new host', { todo: 'loop.ts:153 and 172-176: off() leaves the module focus flag stale; a host made later reads false until the next focus event' }, async () => {
  const { browserHost } = await load();
  const [, off] = browserHost(() => {});
  env.win.fire('blur');
  off();
  env.win.fire('focus');
  const [again] = browserHost(() => {});
  assert.equal(again.focused(), true);
});
