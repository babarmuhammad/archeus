import { test } from 'node:test';
import assert from 'node:assert/strict';
import { sender, CoreError } from '../src/api/transport.ts';
import { explain, keyAfter } from '../src/data/commands.ts';

const g = globalThis as Record<string, unknown>;
const realFetch = globalThis.fetch;
const CUT_OFF = 'The answer was cut off; Core may have applied the change. Run `archeus status` to check.';

async function attempt(method: 'GET' | 'POST', key: string): Promise<CoreError> {
  try {
    await sender()(method, '/v1/x', { idempotency_key: key });
  } catch (e) {
    return e as CoreError;
  }
  assert.fail('expected a CoreError');
}

test('a change whose 200 answer cannot be read is a network refusal marked answered', async () => {
  const bodies: string[] = [];
  g.fetch = (_url: string, init: RequestInit) => {
    bodies.push(String(init.body));
    return Promise.resolve(new Response('{"partial":', { status: 200 }));
  };
  try {
    const key = 'k1';
    const first = await attempt('POST', key);
    assert.equal(first.code, 'network');
    assert.deepEqual(first.detail, { answered: true });
    assert.equal(explain({ status: first.status, code: first.code, detail: first.detail }), CUT_OFF);

    const next = keyAfter(key, 'network', () => 'NEW');
    assert.equal(next, key);
    await attempt('POST', next);
    assert.deepEqual(bodies.map((b) => JSON.parse(b).idempotency_key), ['k1', 'k1']);
  } finally {
    g.fetch = realFetch;
  }
});

test('a read whose 200 answer cannot be read is not marked answered', async () => {
  g.fetch = () => Promise.resolve(new Response('{"partial":', { status: 200 }));
  try {
    const err = await attempt('GET', 'k1');
    assert.equal(err.code, 'network');
    assert.deepEqual(err.detail, {});
    assert.equal(explain({ status: err.status, code: err.code, detail: err.detail }), 'Archeus could not be reached. Nothing was sent.');
  } finally {
    g.fetch = realFetch;
  }
});
