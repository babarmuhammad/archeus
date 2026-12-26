// fyq813: a throwing onFrame must not end the lead reconnect loop (api/stream.ts subscribe).
// Fakes as in stream-lead-gaps.test.ts: a Web Lock that runs its callback at once, a
// BroadcastChannel stub, and a fetch answered from a script; mock timers, no real time.
import { test, mock } from 'node:test';
import assert from 'node:assert/strict';
import { subscribe, type Frame } from '../src/api/stream.ts';
import { paths } from '../src/api/generated.ts';

const g = globalThis as Record<string, unknown>;
const enc = new TextEncoder();

async function settle() {
  for (let i = 0; i < 50; i++) await new Promise<void>((r) => setImmediate(r));
}

test('a throwing onFrame is reported and the reconnect loop keeps going', async () => {
  const saved = {
    navigator: Object.getOwnPropertyDescriptor(globalThis, 'navigator'),
    channel: g.BroadcastChannel,
    fetch: g.fetch,
    reportError: g.reportError,
  };
  mock.timers.enable({ apis: ['setTimeout'] });
  const reported: unknown[] = [];
  g.reportError = (e: unknown) => reported.push(e);
  g.BroadcastChannel = class { onmessage = null; postMessage() {} close() {} };
  Object.defineProperty(globalThis, 'navigator', {
    value: { locks: { request: (_n: string, _o: unknown, cb: () => unknown) => Promise.resolve(cb()) } },
    configurable: true,
    writable: true,
  });
  let streams = 0;
  g.fetch = (path: string) => {
    if (path === paths.sync()) return Promise.resolve(new Response('{"head_seq":0}', { status: 200 }));
    streams++;
    if (streams > 3) return Promise.resolve(new Response('', { status: 401 }));
    const text = `id: ${streams}\nevent: a\ndata: {}\n\n`;
    const body = new ReadableStream<Uint8Array>({
      start(c) {
        c.enqueue(enc.encode(text));
        c.close();
      },
    });
    return Promise.resolve(new Response(body, { status: 200 }));
  };
  try {
    const stop = subscribe('tok', (f: Frame) => {
      throw new Error(`boom on ${f.event}`);
    });
    await settle();
    for (let i = 0; i < 3; i++) {
      mock.timers.tick(250);
      await settle();
    }
    stop();
    assert.ok(streams >= 3, 'the loop reconnects after the throw instead of stopping');
    assert.ok(reported.length >= 3, 'each throw is reported');
    assert.ok(reported.some((e) => (e as Error).message === 'boom on a'));
  } finally {
    mock.timers.reset();
    if (saved.navigator) Object.defineProperty(globalThis, 'navigator', saved.navigator);
    else delete g.navigator;
    g.BroadcastChannel = saved.channel;
    g.fetch = saved.fetch;
    g.reportError = saved.reportError;
  }
});
