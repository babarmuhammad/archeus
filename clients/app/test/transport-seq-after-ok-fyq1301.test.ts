import { test } from 'node:test';
import assert from 'node:assert/strict';
import { sender } from '../src/api/transport.ts';

const g = globalThis as Record<string, unknown>;
const realFetch = globalThis.fetch;

function answer(status: number, body: unknown, seq: string): Promise<Response> {
  return Promise.resolve(
    new Response(JSON.stringify(body), {
      status,
      headers: { 'Content-Type': 'application/json', 'X-Archeus-Seq': seq },
    }),
  );
}

test('an error answer does not move the caller seq mark', async () => {
  g.fetch = () => answer(409, { error: 'conflict' }, '7');
  const seen: Array<[string, number]> = [];
  try {
    await assert.rejects(sender(undefined, (p, s) => seen.push([p, s]))('GET', '/v1/x'));
    assert.deepEqual(seen, []);
  } finally {
    g.fetch = realFetch;
  }
});

test('a successful answer moves the caller seq mark', async () => {
  g.fetch = () => answer(200, {}, '9');
  const seen: Array<[string, number]> = [];
  try {
    await sender(undefined, (p, s) => seen.push([p, s]))('GET', '/v1/x');
    assert.deepEqual(seen, [['/v1/x', 9]]);
  } finally {
    g.fetch = realFetch;
  }
});
