// fyq671: a POST whose answer is lost (connection dropped before a response, or a
// body that is not a whole JSON answer) is marked answered, so the UI does not say
// "Nothing was sent"; a GET is not. A `null` body is no answer, never data.
import { test, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import { sender, CoreError } from '../src/api/transport.ts';

const realFetch = globalThis.fetch;
afterEach(() => { globalThis.fetch = realFetch; });

async function thrown(p: Promise<unknown>): Promise<CoreError> {
  try {
    await p;
  } catch (e) {
    assert.ok(e instanceof CoreError, String(e));
    return e;
  }
  assert.fail('expected a CoreError');
}

test('a POST that never reached an answer is marked answered', async () => {
  globalThis.fetch = async () => { throw new TypeError('fetch failed'); };
  const e = await thrown(sender()('POST', '/x', {}));
  assert.equal(e.code, 'network');
  assert.equal(e.detail.answered, true);
});

test('a GET that never reached an answer is not marked answered', async () => {
  globalThis.fetch = async () => { throw new TypeError('fetch failed'); };
  const e = await thrown(sender()('GET', '/x'));
  assert.equal(e.code, 'network');
  assert.equal(e.detail.answered, undefined);
});

test('a POST whose 2xx body is null is an unreadable answer, not data', async () => {
  globalThis.fetch = async () => new Response('null', { status: 200 });
  const e = await thrown(sender()('POST', '/x', {}));
  assert.equal(e.code, 'network');
  assert.equal(e.detail.answered, true);
});

test('a POST whose 2xx body is an unreadable answer is marked answered', async () => {
  globalThis.fetch = async () => new Response('{"ok":', { status: 200 });
  const e = await thrown(sender()('POST', '/x', {}));
  assert.equal(e.detail.answered, true);
});
