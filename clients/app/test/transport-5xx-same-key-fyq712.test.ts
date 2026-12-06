// fyq712: a POST answered with a non-JSON 5xx (an HTML 502/504 from a proxy) is an
// unknown outcome, like a cut connection: Core may have applied it. The error keeps
// the answered marker, so ActionButton reuses the idempotency key on the retry and
// Core applies the command once.
import { test, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import { sender, CoreError } from '../src/api/transport.ts';
import { keyAfter } from '../src/data/commands.ts';

const g = globalThis as Record<string, unknown>;
const realFetch = globalThis.fetch;

function fakeFetch(reply: () => Response) {
  g.fetch = () => Promise.resolve(reply());
}

async function failure(p: Promise<unknown>): Promise<CoreError> {
  try {
    await p;
  } catch (e) {
    if (e instanceof CoreError) return e;
    throw e;
  }
  assert.fail('expected a CoreError');
}

afterEach(() => {
  g.fetch = realFetch;
});

test('a POST answered 504 with an HTML body is a network error that keeps the answered marker', async () => {
  fakeFetch(() => new Response('<html>504 Gateway Timeout</html>', { status: 504 }));
  const err = await failure(sender()('POST', '/v1/a', { x: 1 }));
  assert.equal(err.code, 'network');
  assert.equal(err.detail.answered, true);
});

test('a POST answered 502 with an HTML body keeps its key on the retry', async () => {
  fakeFetch(() => new Response('<html>502 Bad Gateway</html>', { status: 502 }));
  const err = await failure(sender()('POST', '/v1/a', { x: 1 }));
  const outcome = err.code === 'network' ? 'network' : 'refused';
  assert.equal(keyAfter('k-1', outcome, () => 'fresh'), 'k-1');
});

test('a POST answered 404 with a non-JSON body stays invalid_response (not an unknown outcome)', async () => {
  fakeFetch(() => new Response('<html>404</html>', { status: 404 }));
  const err = await failure(sender()('POST', '/v1/a', { x: 1 }));
  assert.equal(err.status, 404);
  assert.equal(err.code, 'invalid_response');
});

test('a GET answered 502 with a non-JSON body stays invalid_response', async () => {
  fakeFetch(() => new Response('<html>502</html>', { status: 502 }));
  const err = await failure(sender()('GET', '/v1/a'));
  assert.equal(err.status, 502);
  assert.equal(err.code, 'invalid_response');
});
