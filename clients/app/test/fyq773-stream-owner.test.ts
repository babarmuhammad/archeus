// fyq773 OWNER: the SSE parser in api/stream.ts matches 'field: value' only.
// SSE as specified allows CRLF line ends and 'field:value' with no space; the
// pins in stream-parse-gaps.test.ts:119 and :172 document today's behaviour as a
// limit, so the fix needs an owner ruling. These todo tests state the spec
// behaviour and stay non-failing until then.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { subscribe, HEARTBEAT, LOST, OPENED, RESYNC, type Frame } from '../src/api/stream.ts';
import { paths } from '../src/api/generated.ts';

const g = globalThis as Record<string, unknown>;
const enc = new TextEncoder();

async function parsed(text: string): Promise<Frame[]> {
  const body = new ReadableStream<Uint8Array>({
    start(c) {
      c.enqueue(enc.encode(text));
      c.close();
    },
  });
  const anchor = Promise.resolve(new Response('{"head_seq":0}', { status: 200 }));
  g.fetch = (path: string) => (path === paths.sync() ? anchor : Promise.resolve(new Response(body, { status: 200 })));
  g.BroadcastChannel = class { onmessage: unknown = null; postMessage() {} close() {} };
  Object.defineProperty(globalThis, 'navigator', {
    value: { locks: { request: (_n: string, _o: unknown, cb: () => unknown) => Promise.resolve(cb()) } },
    configurable: true,
    writable: true,
  });
  const got: Frame[] = [];
  const stop = subscribe('tok', (f) => got.push(f));
  for (let i = 0; i < 50; i++) await new Promise<void>((r) => setImmediate(r));
  stop();
  return got.filter((f) => f.event !== RESYNC && f.event !== OPENED && f.event !== LOST && f.event !== HEARTBEAT);
}

test('a CRLF-separated frame is emitted (OWNER: stream-parse-gaps.test.ts:119 pins the limit)', { todo: 'OWNER: spec CRLF' }, async () => {
  const [f] = await parsed('id: 1\r\nevent: a\r\ndata: {}\r\n\r\n');
  assert.equal(f?.event, 'a');
});

test('a data field with no space after its colon is parsed (OWNER: stream-parse-gaps.test.ts:172 pins the limit)', { todo: 'OWNER: spec no-space' }, async () => {
  const [f] = await parsed('data:{"a":1}\n\n');
  assert.deepEqual(f?.data, { a: 1 });
});

// fyq773 OWNER: ideas.ts IDEA_PATH ends at LEARNED, which Core never stamps (states.py:75).
// ideas.test.ts pins IDEA_PATH + IDEA_ASIDE to the PRESENTATION keys, so removing it needs that pin's owner.
import { IDEA_PATH } from '../src/state/ideas.ts';

test('the idea path does not end on LEARNED, a step Core never stamps (OWNER: ideas.test.ts pins the key set)', { todo: 'OWNER: ideas key set' }, () => {
  assert.notEqual(IDEA_PATH[IDEA_PATH.length - 1], 'LEARNED');
});
