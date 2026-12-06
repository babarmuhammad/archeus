// pv20-fyq861 (T-9365 #3): snapshot.ts db() ran transaction() and objectStore() inside
// the onsuccess handler, outside the promise executor. A throw there (a connection
// closed by versionchange, a missing store) escaped as an uncaught error and the
// promise never settled, so a cold start with Core down hung on "Connecting".
import { test } from 'node:test';
import assert from 'node:assert/strict';

const fakeIndexedDB = (throwing: boolean) => ({
  open() {
    const req: { result?: unknown; onsuccess?: () => void; onerror?: () => void; onupgradeneeded?: () => void } = {};
    req.result = {
      transaction() {
        if (throwing) throw new Error('InvalidStateError');
        return {};
      },
      close() {},
    };
    setImmediate(() => req.onsuccess?.());
    return req;
  },
});

const hang = new Promise<'hang'>((r) => setTimeout(() => r('hang'), 500).unref());

test('loadSnapshot settles when the database throws inside onsuccess', async () => {
  (globalThis as { indexedDB?: unknown }).indexedDB = fakeIndexedDB(true);
  (globalThis as { location?: unknown }).location = { origin: 'http://core.test' };
  const { loadSnapshot } = await import(`../src/data/snapshot.ts?fyq861=${Date.now()}`);
  const out = await Promise.race([loadSnapshot(), hang]);
  assert.notEqual(out, 'hang');
  assert.equal(out, null);
});
