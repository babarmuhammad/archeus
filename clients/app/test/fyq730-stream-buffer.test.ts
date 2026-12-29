// T-9402 #3: a block with no blank line never ends, so an SSE reader must cap
// its buffer instead of growing it until the 30 s idle timer fires.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { subscribe, type Frame } from '../src/api/stream.ts';

const g = globalThis as Record<string, unknown>;

test('an SSE body with no blank line is cancelled once its buffer grows past the cap', async () => {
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
  let cancelled = false;
  let streams = 0;
  const chunk = new TextEncoder().encode('x'.repeat(64 * 1024));
  g.fetch = (_u: string, init: { headers: Record<string, string> }) => {
    if (init.headers['Last-Event-ID'] === undefined) return Promise.resolve(new Response('{"head_seq":0}', { status: 200 }));
    streams++;
    if (streams > 1) return Promise.resolve(new Response(null, { status: 401 }));
    let sent = 0;
    const body = new ReadableStream<Uint8Array>({
      pull(c) {
        if (sent++ >= 100) return c.close();
        c.enqueue(chunk);
      },
      cancel() {
        cancelled = true;
      },
    });
    return Promise.resolve(new Response(body, { status: 200 }));
  };
  const got: Frame[] = [];
  try {
    const stop = subscribe('tok', (f) => got.push(f));
    for (let i = 0; i < 400 && !got.some((f) => f.event === 'unauthenticated'); i++) {
      await new Promise((r) => setTimeout(r, 10));
    }
    stop();
  } finally {
    if (savedNavigator) Object.defineProperty(globalThis, 'navigator', savedNavigator);
    else delete g.navigator;
    g.BroadcastChannel = savedChannel;
    g.fetch = savedFetch;
  }
  assert.equal(cancelled, true, 'the reader is cancelled, not left to fill a 6 MiB buffer');
});
