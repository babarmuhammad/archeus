// Qwen T-2236 findings, one probe each (round 52). Each probe asserts the correct
// behaviour; a probe marked `todo` still fails for the stated reason and is kept
// until its fix lands (or until the owner decides it, see the handback).
import { test, beforeEach, afterEach, mock } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { register } from 'node:module';
import { href, parse } from '../src/nav/destinations.ts';
import { sender } from '../src/api/transport.ts';
import { announceApproval } from '../src/a11y/announce.ts';
import { subscribe, type Frame } from '../src/api/stream.ts';
import { Chips, type ChipFrame, type Current } from '../src/state/chips.ts';
import { Timeline } from '../src/state/timeline.ts';
import type { Send } from '../src/api/generated.ts';

const g = globalThis as Record<string, unknown>;

// ── F1: a throwing read listener must not turn a successful read into a network error ──

const REACT_STUB = 'export const useCallback = (f) => f; export const useEffect = () => {}; export const useRef = (v) => ({ current: v }); export const useSyncExternalStore = () => undefined;';

register(
  'data:text/javascript,' +
    encodeURIComponent(`
export async function resolve(specifier, context, next) {
  try {
    return await next(specifier, context);
  } catch (e) {
    if (specifier !== 'react') throw e;
    return { url: 'data:text/javascript,' + encodeURIComponent(${JSON.stringify(REACT_STUB)}), shortCircuit: true, format: 'module' };
  }
}`),
);

let cacheLoads = 0;
async function settleAll() {
  for (let i = 0; i < 50; i++) await new Promise<void>((r) => setImmediate(r));
}

test('F1 a read listener that throws leaves the successful read a success and reaches the other listeners', { todo: 'F1 cache.ts:127 readListeners.forEach has no per-listener guard: a throw is caught as a network error and skips later listeners' }, async () => {
  const { store } = (await import(`../src/data/cache.ts?r52=${++cacheLoads}`)) as typeof import('../src/data/cache.ts');
  const send: Send = async <T>(): Promise<T> => 'v1' as T;
  store.configure(send);
  const seen: unknown[] = [];
  store.onRead(() => {
    throw new TypeError('listener');
  });
  store.onRead((_p, d) => seen.push(d));
  const path = '/v1/r52/listener';
  void store.fetch(path);
  await settleAll();
  const snap = store.snapshot(path);
  assert.equal(snap.error, undefined, 'a successful read must not carry a network error');
  assert.deepEqual(seen, ['v1']);
});

// ── F2: the confirm button of ActionButton checks the same guard as the main button ──

test('F2 the confirm dialog button repeats the disabled and connection guard of the main button', { todo: 'F2 ui.tsx:287-296 confirm onClick sends without the why/busy check of the main button' }, () => {
  const src = readFileSync(new URL('../src/components/ui.tsx', import.meta.url), 'utf8');
  const dialog = src.slice(src.indexOf('<dialog'), src.indexOf('</dialog>'));
  assert.match(dialog, /\b(why|busy)\b/, 'the confirm button must not send while why or busy is set');
});

// ── F3: a non-numeric SSE id must not be replayed as Last-Event-ID ──

beforeEach(() => {
  mock.timers.enable({ apis: ['setTimeout'] });
});

afterEach(() => {
  mock.timers.reset();
});

test('F3 a non-numeric SSE id is not sent back as Last-Event-ID on reconnect', { todo: 'F3 stream.ts:43 Number(v) gives NaN and stream.ts:75 sends it; pinned by stream-parse-gaps.test.ts:119' }, async () => {
  const enc = new TextEncoder();
  const savedNavigator = Object.getOwnPropertyDescriptor(globalThis, 'navigator');
  const savedChannel = g.BroadcastChannel;
  const savedFetch = g.fetch;
  Object.defineProperty(globalThis, 'navigator', {
    value: { locks: { request: (_n: string, _o: unknown, cb: () => unknown) => Promise.resolve(cb()) } },
    configurable: true,
    writable: true,
  });
  g.BroadcastChannel = class {
    onmessage: unknown = null;
    postMessage() {}
    close() {}
  };
  const sent: (string | undefined)[] = [];
  g.fetch = (_u: string, init: { headers: Record<string, string> }) => {
    sent.push(init.headers['Last-Event-ID']);
    if (sent.length > 1) return Promise.resolve(new Response(null, { status: 401 }));
    const body = new ReadableStream<Uint8Array>({
      start(c) {
        c.enqueue(enc.encode('id: abc\nevent: x\ndata: {}\n\n'));
        c.close();
      },
    });
    return Promise.resolve(new Response(body, { status: 200 }));
  };
  const got: Frame[] = [];
  try {
    const stop = subscribe('tok', (f) => got.push(f));
    for (let i = 0; i < 50; i++) await new Promise<void>((r) => setImmediate(r));
    mock.timers.tick(10000);
    for (let i = 0; i < 50; i++) await new Promise<void>((r) => setImmediate(r));
    stop();
  } finally {
    if (savedNavigator) Object.defineProperty(globalThis, 'navigator', savedNavigator);
    else delete g.navigator;
    g.BroadcastChannel = savedChannel;
    g.fetch = savedFetch;
  }
  assert.ok(got.some((f) => f.event === 'x'), 'the frame with the bad id is delivered');
  assert.equal(sent.length, 2, 'the stream reconnects once');
  assert.notEqual(sent[1], 'NaN', 'Last-Event-ID must not be NaN');
});

// ── F4: href() encodes kind and tab as it encodes id, so the route parses back ──

test('F4 an object route whose kind or tab holds a slash parses back to itself', { todo: 'F4 nav/destinations.ts:43 interpolates kind and tab without encodeURIComponent' }, () => {
  const withTab = { view: 'object' as const, kind: 'mission', id: 'm_1', tab: 'plan/x', under: 'now' as const };
  assert.deepEqual(parse(href(withTab)), withTab);
  const withKind = { view: 'object' as const, kind: 'knowledge/item', id: 'k_1', tab: undefined, under: 'now' as const };
  assert.deepEqual(parse(href(withKind)), withKind);
});

// ── F6: a non-numeric X-Archeus-Seq is not reported as a seq ──

test('F6 a non-numeric X-Archeus-Seq header is not reported to onSeq', { todo: 'F6 transport.ts:87 passes Number(seq) without a finite check' }, async () => {
  const orig = globalThis.fetch;
  globalThis.fetch = async () => new Response('{}', { status: 200, headers: { 'X-Archeus-Seq': 'garbage' } });
  const seen: unknown[] = [];
  try {
    await sender(undefined, (p, s) => seen.push([p, s]))('GET', '/v1/r52');
  } finally {
    globalThis.fetch = orig;
  }
  assert.deepEqual(seen, []);
});

// ── F9: two approvals announced in one tick each stay visible for the 30 ms window ──

let clock = 1_000_000;
const realNow = Date.now;
class Region {
  private value = '';
  readonly log: [number, string][] = [];
  get textContent(): string {
    return this.value;
  }
  set textContent(v: string) {
    this.value = v;
    this.log.push([clock, v]);
  }
}

function advance(ms: number) {
  for (let i = 0; i < ms; i++) {
    clock += 1;
    mock.timers.tick(1);
  }
}

test('F9 two approvals announced in one tick each stay visible for the 30 ms write window', { todo: 'F9 a11y/announce.ts:44-48 a second assertive write clears and overwrites the first within the same tick; screen-reader delivery is UNVERIFIABLE here' }, () => {
  const regions: Record<string, Region> = { 'live-polite': new Region(), 'live-assertive': new Region() };
  const savedDocument = g.document;
  g.document = { getElementById: (id: string) => regions[id] ?? null };
  Date.now = () => clock;
  try {
    announceApproval('r52-f9-a', 'first');
    announceApproval('r52-f9-b', 'second');
    advance(40);
    const log = regions['live-assertive'].log;
    const i = log.findIndex(([, t]) => t === 'first');
    assert.ok(i >= 0, 'the first approval is written');
    const next = log[i + 1];
    assert.ok(next === undefined || next[0] - log[i][0] >= 30, `the first text is replaced after ${next ? next[0] - log[i][0] : 'never'} ms`);
  } finally {
    advance(40);
    g.document = savedDocument;
    Date.now = realNow;
  }
});

// ── F10: the chipped map evicts by last use, not first insertion ──

const frame = (id: number, ex: string): ChipFrame => ({ id, event: 'execution.hook', data: { subject: { kind: 'execution', id: ex } } });
const act = (seq: number): Current => ({ action_class: 'read', label: 'src/a.py', decision: 'allow', seq });

test('F10 an execution chipped again keeps its guard: the eviction drops the least recently chipped one', { todo: 'F10 state/chips.ts:134 Map.set keeps the first insertion position, so an active execution is evicted first' }, async () => {
  const current: Record<string, Current> = { ex_0: act(1) };
  const c = new Chips(new Timeline(), {
    now: () => 0,
    reduced: () => false,
    read: async (id) => ({ mission_id: id === 'ex_0' ? 'mi_a' : 'mi_off', state: 'RUNNING', current_action: current[id] ?? act(1) }),
  });
  c.show('mi_a');
  let n = 0;
  const hook = (ex: string, seq: number) => {
    current[ex] = act(seq);
    return c.frame(frame(++n, ex));
  };
  await hook('ex_0', 1);
  for (let i = 1; i < 256; i++) await hook(`ex_${i}`, 1);
  await hook('ex_0', 2);
  await hook('ex_256', 1);
  await hook('ex_0', 2);
  assert.deepEqual(
    c.chips('mi_a').map((x) => x.seq),
    [1, 257],
    'the second action of ex_0 was chipped once; its re-delivery must not chip again',
  );
});
