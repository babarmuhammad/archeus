// T-1462: the reconnect loop (api/stream.ts lead, 69-105) and the leader wiring
// (subscribe, 107-134). Fakes: a Web Lock that runs its callback at once and keeps
// the abort signal, a BroadcastChannel that records posts, and a fetch answered from
// a script. Mock timers drive every backoff sleep; no real time passes.
import { test, beforeEach, afterEach, mock } from 'node:test';
import assert from 'node:assert/strict';
import { subscribe, LOST, OPENED, RESYNC, UNAUTHENTICATED, type Frame } from '../src/api/stream.ts';

const g = globalThis as Record<string, unknown>;
const enc = new TextEncoder();

let savedNavigator: PropertyDescriptor | undefined;
let savedChannel: unknown;
let savedFetch: unknown;

let sent: Record<string, string>[];
let answer: (n: number, init: RequestInit) => Promise<Response>;
let got: Frame[];
let posted: Frame[];
let channels: { onmessage: ((m: { data: Frame }) => void) | null; closed: boolean }[];
let lockSignal: AbortSignal | undefined;

// lets the reads, the lock and the subscribe promise chain run to the end
async function settle() {
  for (let i = 0; i < 50; i++) await new Promise<void>((r) => setImmediate(r));
}

// a body of the given chunks; closed when `end`, otherwise open until aborted
function body(parts: string[], end: boolean, signal?: AbortSignal | null) {
  return new ReadableStream<Uint8Array>({
    start(c) {
      for (const p of parts) c.enqueue(enc.encode(p));
      if (end) c.close();
      else signal?.addEventListener('abort', () => c.error(new Error('aborted')));
    },
  });
}

const status = (code: number) => Promise.resolve(new Response('', { status: code }));
const sse = (parts: string[], init: RequestInit, end = true) =>
  Promise.resolve(new Response(body(parts, end, init.signal), { status: 200 }));

// the first frame of every subscription is the lock callback's RESYNC
const kinds = () => got.map((f) => f.event);

beforeEach(() => {
  mock.timers.enable({ apis: ['setTimeout'] });
  sent = [];
  got = [];
  posted = [];
  channels = [];
  lockSignal = undefined;
  answer = () => status(401);
  savedNavigator = Object.getOwnPropertyDescriptor(globalThis, 'navigator');
  savedChannel = g.BroadcastChannel;
  savedFetch = g.fetch;
  Object.defineProperty(globalThis, 'navigator', {
    value: {
      locks: {
        request: (_name: string, opts: { signal?: AbortSignal }, cb: () => unknown) => {
          lockSignal = opts.signal;
          return Promise.resolve(cb());
        },
      },
    },
    configurable: true,
    writable: true,
  });
  g.BroadcastChannel = class {
    onmessage: ((m: { data: Frame }) => void) | null = null;
    closed = false;
    constructor() {
      channels.push(this);
    }
    postMessage(f: Frame) {
      posted.push(f);
    }
    close() {
      this.closed = true;
    }
  };
  g.fetch = (_path: string, init: RequestInit) => {
    sent.push({ ...(init.headers as Record<string, string>) });
    return answer(sent.length, init);
  };
});

afterEach(() => {
  mock.timers.reset();
  if (savedNavigator) Object.defineProperty(globalThis, 'navigator', savedNavigator);
  else delete g.navigator;
  g.BroadcastChannel = savedChannel;
  g.fetch = savedFetch;
});

test('a 401 emits UNAUTHENTICATED once and the loop never retries', async () => {
  answer = () => status(401);
  const stop = subscribe('tok', (f) => got.push(f));
  await settle();
  mock.timers.tick(60000);
  await settle();
  stop();
  assert.equal(sent.length, 1);
  assert.deepEqual(got, [{ event: RESYNC }, { event: UNAUTHENTICATED }]);
});

test('a 410 emits RESYNC then LOST and the next request carries no Last-Event-ID', async () => {
  answer = (n) => (n === 1 ? status(410) : status(401));
  const stop = subscribe('tok', (f) => got.push(f));
  await settle();
  mock.timers.tick(250);
  await settle();
  stop();
  assert.deepEqual(kinds(), [RESYNC, RESYNC, LOST, UNAUTHENTICATED]);
  assert.equal(sent[1]?.['Last-Event-ID'], undefined);
});

test('a reconnect resumes after the highest frame id delivered', async () => {
  answer = (n, init) => (n === 1 ? sse(['id: 3\nevent: a\ndata: {}\n\nid: 4\nevent: b\ndata: {}\n\n'], init) : status(401));
  const stop = subscribe('tok', (f) => got.push(f));
  await settle();
  mock.timers.tick(250);
  await settle();
  stop();
  assert.equal(sent[0]?.['Last-Event-ID'], undefined);
  assert.equal(sent[1]?.['Last-Event-ID'], '4');
  assert.deepEqual(got, [
    { event: RESYNC },
    { event: OPENED },
    { event: 'a', id: '3', data: {} },
    { event: 'b', id: '4', data: {} },
    { event: LOST },
    { event: UNAUTHENTICATED },
  ]);
});

test('an in-stream cursor_expired is not forwarded: it resyncs and clears the cursor', async () => {
  answer = (n, init) => (n === 1 ? sse(['id: 9\nevent: x\ndata: {}\n\nevent: cursor_expired\ndata: {}\n\n'], init) : status(401));
  const stop = subscribe('tok', (f) => got.push(f));
  await settle();
  mock.timers.tick(250);
  await settle();
  stop();
  assert.deepEqual(kinds(), [RESYNC, OPENED, 'x', RESYNC, LOST, UNAUTHENTICATED]);
  assert.equal(sent[1]?.['Last-Event-ID'], undefined);
});

test('a shutdown frame is swallowed and leaves the cursor where it was', async () => {
  answer = (n, init) => (n === 1 ? sse(['id: 2\nevent: x\ndata: {}\n\nid: 9\nevent: shutdown\ndata: {}\n\n'], init) : status(401));
  const stop = subscribe('tok', (f) => got.push(f));
  await settle();
  mock.timers.tick(250);
  await settle();
  stop();
  assert.deepEqual(kinds(), [RESYNC, OPENED, 'x', LOST, UNAUTHENTICATED]);
  assert.equal(sent[1]?.['Last-Event-ID'], '2');
});

test('failed attempts back off 250, 500, 1000, 2000, 4000, 8000, 8000 ms', async () => {
  answer = () => status(500);
  const stop = subscribe('tok', (f) => got.push(f));
  await settle();
  assert.equal(sent.length, 1);
  const delays = [250, 500, 1000, 2000, 4000, 8000, 8000];
  for (let i = 0; i < delays.length; i++) {
    mock.timers.tick(delays[i] - 1);
    await settle();
    assert.equal(sent.length, i + 1, `no retry before ${delays[i]} ms`);
    mock.timers.tick(1);
    await settle();
    assert.equal(sent.length, i + 2, `retry at ${delays[i]} ms`);
  }
  stop();
});

test('a 200 that opens with no frame keeps the doubled backoff', async () => {
  answer = (n, init) => (n <= 2 ? status(500) : n === 3 ? sse([], init) : status(500));
  const stop = subscribe('tok', (f) => got.push(f));
  await settle();
  mock.timers.tick(250); // fail 1 slept 250
  await settle();
  mock.timers.tick(500); // fail 2 slept 500, so the delay is now 1000
  await settle();
  assert.equal(sent.length, 3);
  // the 200 at attempt 3 delivers no frame, so its loss sleeps the doubled 1000
  mock.timers.tick(999);
  await settle();
  assert.equal(sent.length, 3);
  mock.timers.tick(1);
  await settle();
  assert.equal(sent.length, 4);
  stop();
});

test('a 200 that delivers a frame resets the backoff to 250 ms', async () => {
  answer = (n, init) => (n <= 2 ? status(500) : n === 3 ? sse(['id: 1\nevent: x\ndata: {}\n\n'], init) : status(500));
  const stop = subscribe('tok', (f) => got.push(f));
  await settle();
  mock.timers.tick(250);
  await settle();
  mock.timers.tick(500); // the delay is now 1000
  await settle();
  assert.equal(sent.length, 3);
  // the frame at attempt 3 resets the delay, so its loss sleeps 250
  mock.timers.tick(249);
  await settle();
  assert.equal(sent.length, 3);
  mock.timers.tick(1);
  await settle();
  assert.equal(sent.length, 4);
  stop();
});

test('a network error is LOST and retried, never UNAUTHENTICATED', async () => {
  answer = (n) => (n === 1 ? Promise.reject(new TypeError('fetch failed')) : status(401));
  const stop = subscribe('tok', (f) => got.push(f));
  await settle();
  mock.timers.tick(250);
  await settle();
  stop();
  assert.deepEqual(kinds(), [RESYNC, LOST, UNAUTHENTICATED]);
  assert.equal(sent.length, 2);
});

test('a 500 emits LOST without OPENED and backs off', async () => {
  answer = (n) => (n === 1 ? status(500) : status(401));
  const stop = subscribe('tok', (f) => got.push(f));
  await settle();
  assert.deepEqual(kinds(), [RESYNC, LOST]);
  mock.timers.tick(250);
  await settle();
  stop();
  assert.deepEqual(kinds(), [RESYNC, LOST, UNAUTHENTICATED]);
});

test('cleanup stops the loop; the lead frames are posted and a HELLO is answered with OPENED', async () => {
  answer = (n, init) => (n === 1 ? sse(['id: 1\nevent: x\ndata: {}\n\n'], init, false) : status(401));
  const stop = subscribe('tok', (f) => got.push(f));
  await settle();
  // the leader posts its frames to the other tabs: HELLO on subscribe, then OPENED and x
  assert.deepEqual(posted, [{ event: 'hello' }, { event: OPENED }, { event: 'x', id: '1', data: {} }]);
  // another tab says hello while this stream is open: the leader answers OPENED
  const channel = channels[0];
  channel?.onmessage?.({ data: { event: 'hello' } });
  assert.deepEqual(posted.at(-1), { event: OPENED });
  stop();
  await settle();
  assert.equal(lockSignal?.aborted, true);
  assert.equal(channel?.closed, true);
  // the open body is cut by the abort: no LOST, no retry, no further frame
  mock.timers.tick(60000);
  await settle();
  assert.equal(sent.length, 1);
  assert.deepEqual(kinds(), [RESYNC, OPENED, 'x']);
});
