// T-1461: the SSE block parser and body reader in api/stream.ts (parse 29-48,
// read 50-65). Neither is exported, so each probe drives subscribe with a fake
// lock, a fake BroadcastChannel and a fake fetch whose body is the probe's bytes.
// Core writes LF-only blocks of 'field: value' lines (archeus/api/sse.py), and
// the limits below pin what the parser does with shapes Core does not send.
import { test, beforeEach, afterEach, mock } from 'node:test';
import assert from 'node:assert/strict';
import { subscribe, HEARTBEAT, LOST, OPENED, RESYNC, type Frame } from '../src/api/stream.ts';
import { paths } from '../src/api/generated.ts';

const g = globalThis as Record<string, unknown>;
const enc = new TextEncoder();
let savedNavigator: PropertyDescriptor | undefined;
let savedChannel: unknown;
let savedFetch: unknown;

const bytes = (s: string) => enc.encode(s);

// lets the stream reads and the subscribe promise chain run to the end
async function settle() {
  for (let i = 0; i < 50; i++) await new Promise<void>((r) => setImmediate(r));
}

// one scripted response whose body is the given chunks, then closed
function respond(parts: Uint8Array[]) {
  const body = new ReadableStream<Uint8Array>({
    start(c) {
      for (const p of parts) c.enqueue(p);
      c.close();
    },
  });
  g.fetch = (path: string) => (path === paths.sync() ? anchor() : Promise.resolve(new Response(body, { status: 200 })));
}

// the /v1/sync anchor a lead takes before it opens a stream (head_seq 0)
const anchor = () => Promise.resolve(new Response('{"head_seq":0}', { status: 200 }));

// the frames a body produces, without the lead's own RESYNC, OPENED and LOST
async function parsed(parts: Uint8Array[]): Promise<Frame[]> {
  respond(parts);
  const got: Frame[] = [];
  const stop = subscribe('tok', (f) => got.push(f));
  await settle();
  stop();
  return got.filter((f) => f.event !== RESYNC && f.event !== OPENED && f.event !== LOST);
}

beforeEach(() => {
  mock.timers.enable({ apis: ['setTimeout'] });
  savedNavigator = Object.getOwnPropertyDescriptor(globalThis, 'navigator');
  savedChannel = g.BroadcastChannel;
  savedFetch = g.fetch;
  // the lock runs its callback at once; the channel is inert
  Object.defineProperty(globalThis, 'navigator', {
    value: { locks: { request: (_name: string, _opts: unknown, cb: () => unknown) => Promise.resolve(cb()) } },
    configurable: true,
    writable: true,
  });
  g.BroadcastChannel = class {
    onmessage: unknown = null;
    postMessage() {}
    close() {}
  };
});

afterEach(() => {
  mock.timers.reset();
  if (savedNavigator) Object.defineProperty(globalThis, 'navigator', savedNavigator);
  else delete g.navigator;
  g.BroadcastChannel = savedChannel;
  g.fetch = savedFetch;
});

test('a block with id, event and JSON data is one frame with all three', async () => {
  assert.deepEqual(await parsed([bytes('id: 7\nevent: execution.ended\ndata: {"a":1}\n\n')]), [
    { event: 'execution.ended', id: '7', data: { a: 1 } },
  ]);
});

test('a comment-only block is a heartbeat', async () => {
  assert.deepEqual(await parsed([bytes(': keepalive\n\n')]), [{ event: HEARTBEAT }]);
});

test('an empty block between two blank lines emits nothing', async () => {
  assert.deepEqual(await parsed([bytes('\n\n')]), []);
});

test('a field value keeps every colon after the first ": "', async () => {
  assert.deepEqual(await parsed([bytes('event: a: b\n\n')]), [{ event: 'a: b' }]);
});

test('a frame split across chunks, and a UTF-8 character split across chunks, decode as one chunk does', async () => {
  const text = 'id: 1\nevent: note\ndata: {"t":"é"}\n\n';
  const whole = await parsed([bytes(text)]);
  assert.deepEqual(whole, [{ event: 'note', id: '1', data: { t: 'é' } }]);
  // split inside the two bytes of 'é'
  const cut = bytes('id: 1\nevent: note\ndata: {"t":"').length + 1;
  const b = bytes(text);
  assert.deepEqual(await parsed([b.slice(0, cut), b.slice(cut)]), whole);
  // split inside a field name
  assert.deepEqual(await parsed([bytes('id: 1\nevent: no'), bytes('te\ndata: {"t":"é"}\n\n')]), whole);
});

test('two complete frames in one chunk are both emitted in order; a partial tail waits for its blank line', async () => {
  const two = 'id: 1\nevent: a\ndata: {}\n\nid: 2\nevent: b\ndata: {}\n\n';
  assert.deepEqual(await parsed([bytes(two + 'id: 3\nevent: c')]), [
    { event: 'a', id: '1', data: {} },
    { event: 'b', id: '2', data: {} },
  ]);
  assert.deepEqual(await parsed([bytes(two + 'id: 3\nevent: c'), bytes('\ndata: {}\n\n')]), [
    { event: 'a', id: '1', data: {} },
    { event: 'b', id: '2', data: {} },
    { event: 'c', id: '3', data: {} },
  ]);
});

// LIMIT, not a defect: Core writes LF only (sse.py), so a CRLF block never matches
// '\n\n' and the unterminated tail is dropped when the body ends.
test('CRLF-separated frames are not emitted (documented limit)', async () => {
  assert.deepEqual(await parsed([bytes('id: 1\r\nevent: a\r\ndata: {}\r\n\r\n')]), []);
});

test('a non-numeric id is dropped and the frame keeps its event', async () => {
  const [f] = await parsed([bytes('id: abc\nevent: x\n\n')]);
  assert.equal(f?.event, 'x');
  assert.equal(f?.id, undefined);
});

// Q173: a non-JSON data line is dropped; the stream stays up and its id is kept
test('a non-JSON data line is dropped without LOST and the stream keeps reading', async () => {
  g.fetch = (path: string) =>
    path === paths.sync()
      ? anchor()
      : Promise.resolve(
          new Response(
            new ReadableStream<Uint8Array>({
              start(c) {
                c.enqueue(bytes('id: 5\nevent: x\ndata: {bad\n\nid: 6\nevent: y\ndata: {}\n\n'));
              },
            }),
            { status: 200 },
          ),
        );
  const got: Frame[] = [];
  const stop = subscribe('tok', (f) => got.push(f));
  await settle();
  stop();
  assert.deepEqual(
    got.map((f) => f.event),
    [OPENED, RESYNC, 'y'],
  );
});

test('a dropped non-JSON data line still advances the Last-Event-ID of the reconnect', async () => {
  const sent: (string | undefined)[] = [];
  g.fetch = (path: string, init: { headers: Record<string, string> }) => {
    if (path === paths.sync()) return anchor();
    sent.push(init.headers['Last-Event-ID']);
    if (sent.length > 1) return Promise.resolve(new Response(null, { status: 401 }));
    return Promise.resolve(new Response(new ReadableStream<Uint8Array>({ start(c) { c.enqueue(bytes('id: 5\nevent: x\ndata: {bad\n\n')); c.close(); } }), { status: 200 }));
  };
  const stop = subscribe('tok', () => undefined);
  await settle();
  mock.timers.tick(250);
  await settle();
  stop();
  assert.equal(sent[1], '5');
});

// LIMIT: 'data:' with no space after the colon is not matched by indexOf(': ').
// Core writes 'data: ' with a space (sse.py), so this pins the parser's behaviour.
test('a data field with no space after its colon is not parsed (documented limit)', async () => {
  assert.deepEqual(await parsed([bytes('data:{"a":1}\n\n')]), [{ event: 'message' }]);
});

test('an id above 2^53 keeps its exact digits (Core allows 18)', async () => {
  const [f] = await parsed([bytes('id: 999999999999999999\nevent: x\ndata: {}\n\n')]);
  assert.equal(f.id, '999999999999999999');
});

test('an id longer than 18 digits is dropped, not rounded or sent back', async () => {
  const [f] = await parsed([bytes('id: 9999999999999999999\nevent: x\ndata: {}\n\n')]);
  assert.equal(f?.event, 'x');
  assert.equal(f?.id, undefined);
});
