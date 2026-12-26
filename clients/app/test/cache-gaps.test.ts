// T-1460: the read cache's Store (data/cache.ts 66-153): signal, subscribe, fetch
// and invalidate. The class is not exported, so every test loads a fresh copy of
// the module (a unique query string is a new module instance) and drives its
// singleton `store` with a fake send. cache.ts imports react for its hooks, which
// this suite never calls; a loader hook stands in for react only where it is not
// installed, so the suite runs without node_modules. Mock timers drive the 50 ms
// invalidation batch and the 4000 ms settle; no real time passes.
import { test, beforeEach, afterEach, mock } from 'node:test';
import assert from 'node:assert/strict';
import { register } from 'node:module';
import { CoreError } from '../src/api/transport.ts';
import type { Send } from '../src/api/generated.ts';
import { canCommand } from '../src/data/connection.ts';

type Cache = typeof import('../src/data/cache.ts');

const REACT_STUB = [
  'export const useCallback = (f) => f;',
  'export const useEffect = () => {};',
  'export const useRef = (v) => ({ current: v });',
  'export const useSyncExternalStore = () => undefined;',
].join('\n');

// react is only needed by the hooks; resolve it to the stub when it is absent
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

let instances = 0;
const load = (): Promise<Cache> => import(`../src/data/cache.ts?fresh=${++instances}`) as Promise<Cache>;

// lets the fake sends, the reads they resolve and the store's promise chain run
async function settle() {
  for (let i = 0; i < 50; i++) await new Promise<void>((r) => setImmediate(r));
}

// a fake Send that records every read path and answers from `answer`
function fakeSend(answer: (path: string) => Promise<unknown>) {
  const reads: string[] = [];
  const send: Send = async <T>(_method: string, path: string): Promise<T> => {
    reads.push(path);
    return (await answer(path)) as T;
  };
  return { send, reads };
}

function deferred<T>() {
  let resolve!: (v: T) => void;
  let reject!: (e: unknown) => void;
  const promise = new Promise<T>((a, b) => {
    resolve = a;
    reject = b;
  });
  return { promise, resolve, reject };
}

const noop = () => undefined;

beforeEach(() => {
  mock.timers.enable({ apis: ['setTimeout'] });
});

afterEach(() => {
  mock.timers.reset();
});

test('the first subscriber reads an empty entry; a second listener on a current snapshot does not', async () => {
  const { store } = await load();
  const { send, reads } = fakeSend(async () => 'v1');
  store.configure(send);
  const path = '/v1/t1460/first';
  store.subscribe(path, noop);
  await settle();
  store.subscribe(path, noop);
  await settle();
  assert.deepEqual(reads, [path]);
  assert.equal(store.snapshot(path).data, 'v1');
});

test('a fetch during an in-flight read collapses into exactly one more read', async () => {
  const { store } = await load();
  const gates = [deferred<string>(), deferred<string>()];
  let call = 0;
  const { send, reads } = fakeSend(() => gates[call++].promise);
  store.configure(send);
  const path = '/v1/t1460/collapse';
  void store.fetch(path);
  void store.fetch(path);
  void store.fetch(path);
  assert.equal(reads.length, 1);
  gates[0].resolve('v1');
  await settle();
  assert.equal(reads.length, 2);
  gates[1].resolve('v2');
  await settle();
  assert.equal(reads.length, 2);
  assert.equal(store.snapshot(path).data, 'v2');
});

test('a failed read keeps the last data, sets a network error and clears pending', async () => {
  const { store } = await load();
  let fail = false;
  const { send } = fakeSend(async () => {
    if (fail) throw new TypeError('connection reset');
    return 'v1';
  });
  store.configure(send);
  const path = '/v1/t1460/network';
  void store.fetch(path);
  await settle();
  fail = true;
  void store.fetch(path);
  await settle();
  const snap = store.snapshot(path);
  assert.equal(snap.data, 'v1');
  assert.equal(snap.pending, false);
  assert.equal(snap.error?.status, 0);
  assert.equal(snap.error?.code, 'network');
});

test('a 401 signs out without bumping the generation, so nothing is re-read', async () => {
  const { store } = await load();
  let deny = false;
  const { send, reads } = fakeSend(async () => {
    if (deny) throw new CoreError(401, 'unauthorized', {});
    return 'v1';
  });
  store.configure(send);
  const path = '/v1/t1460/unauthorized';
  store.subscribe(path, noop);
  await settle();
  store.signal('stream_open'); // connecting -> live, generation 0
  const before = store.conn;
  assert.equal(before.conn, 'live');
  deny = true;
  void store.fetch(path);
  await settle();
  assert.equal(store.conn.conn, 'unauthenticated');
  assert.equal(store.conn.gen, before.gen);
  const count = reads.length;
  mock.timers.tick(200);
  await settle();
  assert.equal(reads.length, count);
});

test('a resync re-reads shown reads in one 50 ms batch and drops hidden ones', async () => {
  const { store } = await load();
  const { send, reads } = fakeSend(async (p) => `${p}!`);
  store.configure(send);
  const shown = '/v1/t1460/shown';
  const hidden = '/v1/t1460/hidden';
  store.subscribe(shown, noop);
  void store.fetch(hidden);
  await settle();
  assert.deepEqual(reads, [shown, hidden]);
  store.signal('resync'); // connecting, generation 1: everything is stale
  mock.timers.tick(49);
  await settle();
  assert.equal(reads.length, 2);
  mock.timers.tick(1);
  await settle();
  assert.deepEqual(reads, [shown, hidden, shown]);
  assert.equal(store.snapshot(shown).gen, 1);
  // the hidden entry was dropped: its next subscribe starts from an empty entry
  assert.equal(store.snapshot(hidden).gen, -1);
  store.subscribe(hidden, noop);
  await settle();
  assert.deepEqual(reads.slice(3), [hidden]);
});

test('two invalidations within 50 ms share one timer; both predicates apply and an unmatched path is not read', async () => {
  const { store } = await load();
  const { send, reads } = fakeSend(async (p) => p);
  store.configure(send);
  const a = '/v1/t1460/a';
  const b = '/v1/t1460/b';
  const c = '/v1/t1460/c';
  for (const p of [a, b, c]) store.subscribe(p, noop);
  await settle();
  assert.equal(reads.length, 3);
  store.invalidate((p) => p === a);
  mock.timers.tick(10);
  store.invalidate((p) => p === b);
  mock.timers.tick(39);
  await settle();
  assert.equal(reads.length, 3, 'nothing before the first 50 ms is up');
  mock.timers.tick(1);
  await settle();
  assert.deepEqual(reads.slice(3), [a, b]);
});

test('a subscribe after a generation bump reads at once, even though the entry is not empty', async () => {
  const { store } = await load();
  const { send, reads } = fakeSend(async () => 'v1');
  store.configure(send);
  const path = '/v1/t1460/bumped';
  void store.fetch(path);
  await settle();
  assert.equal(reads.length, 1);
  store.signal('resync'); // generation 1; the entry has no listener yet, so it waits for the batch
  store.subscribe(path, noop);
  assert.equal(reads.length, 2, 'the read starts inside subscribe');
  await settle();
  assert.equal(store.snapshot(path).gen, 1);
});

test('a refetch keeps the old data while pending and replaces it when the answer lands', async () => {
  const { store } = await load();
  const gate = deferred<string>();
  let call = 0;
  const { send } = fakeSend(() => (call++ === 0 ? Promise.resolve('v1') : gate.promise));
  store.configure(send);
  const path = '/v1/t1460/pending';
  void store.fetch(path);
  await settle();
  void store.fetch(path);
  const during = store.snapshot(path);
  assert.equal(during.pending, true);
  assert.equal(during.data, 'v1');
  gate.resolve('v2');
  await settle();
  assert.equal(store.snapshot(path).pending, false);
  assert.equal(store.snapshot(path).data, 'v2');
});

// A RESYNC a few seconds after another (App.tsx:201 maps each to signal('resync'))
// restarts the 4 s "Back" instead of letting the first timer end it early.
test(
  'a second resync restarts the 4 s settle timer',
  async () => {
    const { store } = await load();
    const { send } = fakeSend(async () => 'v1');
    store.configure(send);
    store.signal('stream_open'); // connecting -> live
    store.signal('resync'); // live -> resynced at t=0, settle due at t=4000
    mock.timers.tick(3000);
    store.signal('resync'); // resynced again at t=3000, settle due at t=7000
    mock.timers.tick(1000); // t=4000: the first timer fires here
    assert.equal(store.conn.conn, 'resynced', 'still resynced 4 s after the last resync is not yet due');
    mock.timers.tick(3000); // t=7000
    assert.equal(store.conn.conn, 'live');
  },
);

test('a read before configure is a no-op, and a later subscribe reads normally', async () => {
  const { store } = await load();
  const path = '/v1/t1460/unconfigured';
  void store.fetch(path);
  await settle();
  assert.equal(store.snapshot(path).pending, true);
  assert.equal(store.snapshot(path).data, undefined);
  const { send, reads } = fakeSend(async () => 'v1');
  store.configure(send);
  store.subscribe(path, noop);
  await settle();
  assert.deepEqual(reads, [path]);
  assert.equal(store.snapshot(path).data, 'v1');
});

test('a read nobody shows any more is evicted, not kept until a frame matches it (pv20-fyq59 11)', async () => {
  const { store } = await load();
  const { send } = fakeSend(async () => 'hits');
  store.configure(send);
  const path = '/v1/search?q=pv20-fyq59-probe';
  const off = store.subscribe(path, noop);
  await settle();
  off();
  await settle();
  assert.equal(store.snapshot(path).data, undefined);
});

test('a cold start open is live at once: the RESYNC straight after the first OPENED is not a resync', async () => {
  const { store } = await load();
  store.configure(fakeSend(async () => 'v1').send);
  store.open(); // connecting -> live (stream.ts emits RESYNC right after the first OPENED)
  store.resync();
  assert.equal(store.conn.conn, 'live');
  assert.equal(canCommand(store.conn.conn), true);
  mock.timers.tick(4000);
  assert.equal(store.conn.conn, 'live', 'no settle timer: nothing was resynced');
});

test('a RESYNC after a drop, or from a live stream that already opened, still resyncs and is not commandable until settled', async () => {
  const { store } = await load();
  store.configure(fakeSend(async () => 'v1').send);
  store.open();
  store.resync();
  store.signal('stream_lost');
  store.open(); // reconnecting -> resynced
  store.resync();
  assert.equal(store.conn.conn, 'resynced');
  assert.equal(canCommand(store.conn.conn), false);
  mock.timers.tick(4000);
  assert.equal(store.conn.conn, 'live');
  store.signal('frame');
  store.resync(); // a takeover from a live stream
  assert.equal(store.conn.conn, 'resynced');
});
