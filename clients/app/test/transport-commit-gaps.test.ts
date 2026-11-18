// T-fyq58: a device-token write is durable only when its transaction commits.
// transport.ts store() resolves on the request's success, which fires before
// the commit, so an abort after it leaves the caller told "saved". The fake
// below fires the request success first, then aborts the transaction.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { clearToken } from '../src/api/transport.ts';

const g = globalThis as Record<string, unknown>;

test('clearToken rejects when its transaction aborts after the delete request succeeded', { todo: 'transport.ts:32 store() resolves on req.onsuccess, before the transaction commits' }, async () => {
  const saved = g.indexedDB;
  const error = new Error('quota');
  g.indexedDB = {
    open: () => {
      const open: Record<string, unknown> = {};
      const tx: Record<string, unknown> = { error, objectStore: () => ({ delete: () => abortAfterSuccess() }) };
      open.result = { transaction: () => tx };
      setTimeout(() => (open.onsuccess as () => void)?.());
      function abortAfterSuccess() {
        const req: Record<string, unknown> = { result: undefined };
        setTimeout(() => {
          (req.onsuccess as () => void)?.();
          setTimeout(() => (tx.onabort as () => void)?.());
        });
        return req;
      }
      return open;
    },
  };
  try {
    await assert.rejects(clearToken(), error);
  } finally {
    g.indexedDB = saved;
  }
});
