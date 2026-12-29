// T-1462: the reconnect loop (api/stream.ts lead, 69-105) and the leader wiring
// (subscribe, 107-134). Fakes: a Web Lock that runs its callback at once and keeps
// the abort signal, a BroadcastChannel that records posts, and a fetch answered from
// a script. Mock timers drive every backoff sleep; no real time passes.
import { test, beforeEach, afterEach, mock } from 'node:test';
import assert from 'node:assert/strict';
import { subscribe, HEARTBEAT, LOST, OPENED, RESYNC, UNAUTHENTICATED, type Frame } from '../src/api/stream.ts';
import { paths } from '../src/api/generated.ts';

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
let lockDone: Promise<unknown> | undefined; // the lead loop's promise, settled when the loop returns
let head: number; // head_seq the /v1/sync anchor answers
let order: string[]; // 'sync' or 'stream', in the order the requests were sent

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
          lockDone = Promise.resolve(cb());
          return lockDone;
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
  head = 5;
  order = [];
  g.fetch = (path: string, init: RequestInit) => {
    if (path === paths.sync()) {
      order.push('sync');
      return Promise.resolve(new Response(JSON.stringify({ head_seq: head }), { status: 200 }));
    }
    order.push('stream');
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
  assert.deepEqual(got, [{ event: UNAUTHENTICATED }]);
});

test('a 410 emits LOST, then the next request is anchored again and carries the new head', async () => {
  answer = (n) => (n === 1 ? status(410) : status(401));
  const stop = subscribe('tok', (f) => got.push(f));
  await settle();
  mock.timers.tick(250);
  await settle();
  stop();
  assert.deepEqual(kinds(), [LOST, UNAUTHENTICATED]);
  assert.deepEqual(order, ['sync', 'stream', 'sync', 'stream']);
  assert.equal(sent[1]?.['Last-Event-ID'], '5');
});

test('a reconnect resumes after the highest frame id delivered', async () => {
  answer = (n, init) => (n === 1 ? sse(['id: 3\nevent: a\ndata: {}\n\nid: 4\nevent: b\ndata: {}\n\n'], init) : status(401));
  const stop = subscribe('tok', (f) => got.push(f));
  await settle();
  mock.timers.tick(250);
  await settle();
  stop();
  assert.equal(sent[0]?.['Last-Event-ID'], '5');
  assert.equal(sent[1]?.['Last-Event-ID'], '4');
  assert.deepEqual(got, [
    { event: OPENED },
    { event: RESYNC },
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
  assert.deepEqual(kinds(), [OPENED, RESYNC, 'x', LOST, UNAUTHENTICATED]);
  assert.equal(sent[1]?.['Last-Event-ID'], '5'); // the cursor 9 is dropped: anchored on the head
});

test('a shutdown frame is swallowed and leaves the cursor where it was', async () => {
  answer = (n, init) => (n === 1 ? sse(['id: 2\nevent: x\ndata: {}\n\nid: 9\nevent: shutdown\ndata: {}\n\n'], init) : status(401));
  const stop = subscribe('tok', (f) => got.push(f));
  await settle();
  mock.timers.tick(250);
  await settle();
  stop();
  assert.deepEqual(kinds(), [OPENED, RESYNC, 'x', LOST, UNAUTHENTICATED]);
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
  assert.deepEqual(kinds(), [LOST, UNAUTHENTICATED]);
  assert.equal(sent.length, 2);
});

test('a 500 emits LOST without OPENED and backs off', async () => {
  answer = (n) => (n === 1 ? status(500) : status(401));
  const stop = subscribe('tok', (f) => got.push(f));
  await settle();
  assert.deepEqual(kinds(), [LOST]);
  mock.timers.tick(250);
  await settle();
  stop();
  assert.deepEqual(kinds(), [LOST, UNAUTHENTICATED]);
});

test('cleanup stops the loop; the lead frames are posted and a HELLO is answered with OPENED', async () => {
  answer = (n, init) => (n === 1 ? sse(['id: 1\nevent: x\ndata: {}\n\n'], init, false) : status(401));
  const stop = subscribe('tok', (f) => got.push(f));
  await settle();
  // the leader posts its frames to the other tabs: HELLO on subscribe, then OPENED and x
  assert.deepEqual(posted, [{ event: 'hello' }, { event: OPENED }, { event: RESYNC }, { event: 'x', id: '1', data: {} }]);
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
  assert.deepEqual(kinds(), [OPENED, RESYNC, 'x']);
});

test('a takeover anchors first: the stream opens from the head before RESYNC is emitted', async () => {
  answer = (n, init) => (n === 1 ? sse(['id: 6\nevent: x\ndata: {}\n\n'], init, false) : status(401));
  const stop = subscribe('tok', (f) => got.push(f));
  await settle();
  stop();
  assert.deepEqual(order, ['sync', 'stream']);
  assert.equal(sent[0]?.['Last-Event-ID'], '5');
  assert.deepEqual(kinds(), [OPENED, RESYNC, 'x']);
});

test('the takeover RESYNC is broadcast to the other tabs after the stream opens', async () => {
  answer = (n, init) => (n === 1 ? sse(['id: 6\nevent: x\ndata: {}\n\n'], init, false) : status(401));
  const stop = subscribe('tok', (f) => got.push(f));
  await settle();
  stop();
  assert.deepEqual(
    posted.map((f) => f.event),
    ['hello', OPENED, RESYNC, 'x'],
  );
});

test('a 410 re-anchors before reconnecting and RESYNC waits for the new stream to open', async () => {
  answer = (n, init) => (n === 1 ? status(410) : n === 2 ? sse(['id: 13\nevent: x\ndata: {}\n\n'], init, false) : status(401));
  const stop = subscribe('tok', (f) => got.push(f));
  await settle();
  mock.timers.tick(250);
  await settle();
  stop();
  assert.deepEqual(order, ['sync', 'stream', 'sync', 'stream']);
  assert.equal(sent[1]?.['Last-Event-ID'], '5');
  assert.deepEqual(kinds(), [LOST, OPENED, RESYNC, 'x']);
});

test('a stream silent for 30 s with no frame or heartbeat is LOST and reconnects', async () => {
  let push!: ReadableStreamDefaultController<Uint8Array>;
  answer = (n) =>
    n === 1
      ? Promise.resolve(
          new Response(
            new ReadableStream<Uint8Array>({
              start(c) {
                push = c;
                c.enqueue(enc.encode('id: 1\nevent: x\ndata: {}\n\n'));
              },
            }),
            { status: 200 },
          ),
        )
      : status(401);
  const stop = subscribe('tok', (f) => got.push(f));
  await settle();
  mock.timers.tick(20000);
  push.enqueue(enc.encode(': hb\n\n')); // a heartbeat restarts the 30 s
  await settle();
  mock.timers.tick(29999);
  await settle();
  assert.equal(kinds().includes(LOST), false);
  mock.timers.tick(1);
  await settle();
  assert.equal(kinds().at(-1), LOST);
  mock.timers.tick(250);
  await settle();
  stop();
  assert.equal(sent.length, 2);
  assert.deepEqual(kinds(), [OPENED, RESYNC, 'x', HEARTBEAT, LOST, UNAUTHENTICATED]);
});

test('fyq510: stop during the backoff sleep ends the lead loop at once, not after the sleep', async () => {
  answer = () => status(500);
  const stop = subscribe('tok', (f) => got.push(f));
  await settle();
  assert.deepEqual(kinds(), [LOST]);
  stop();
  let done = false;
  void lockDone?.then(() => (done = true));
  await settle();
  assert.equal(done, true, 'the loop still sleeps its backoff and holds the lock');
});

test('fyq518: each backoff sleep removes its abort listener when the timer fires', async () => {
  answer = () => status(500);
  const stop = subscribe('tok', (f) => got.push(f));
  const signal = lockSignal as AbortSignal;
  let adds = 0;
  let removes = 0;
  const add = signal.addEventListener.bind(signal);
  const remove = signal.removeEventListener.bind(signal);
  signal.addEventListener = (type: string, l: EventListenerOrEventListenerObject, o?: AddEventListenerOptions | boolean) => {
    if (type === 'abort') adds++;
    add(type, l, o);
  };
  signal.removeEventListener = (type: string, l: EventListenerOrEventListenerObject, o?: EventListenerOptions | boolean) => {
    if (type === 'abort') removes++;
    remove(type, l, o);
  };
  await settle();
  for (let i = 0; i < 10; i++) {
    mock.timers.tick(8000);
    await settle();
  }
  stop();
  assert.ok(sent.length > 3, 'the loop reconnected several times');
  assert.ok(adds > 3, 'each backoff sleep registered a listener');
  assert.equal(adds - removes, 0, 'no abort listener is left on the shared signal after its sleep ended');
});

test('fyq518: a sleep started with an already-aborted signal resolves at once', async () => {
  let stopNow: (() => void) | undefined;
  answer = () => {
    stopNow?.(); // stop arrives while the reconnect request is in flight
    return status(500);
  };
  stopNow = subscribe('tok', (f) => got.push(f));
  let done = false;
  void lockDone?.then(() => (done = true));
  await settle();
  assert.equal(done, true, 'the loop waited the full backoff although its signal was already aborted');
});
