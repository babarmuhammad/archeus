// pv20-fyq71: every IndexedDB helper opens a new database connection per call and
// never closes it (data/snapshot.ts db(), api/transport.ts store()). The snapshot
// writes after every Now read, so the handles pile up for the life of the page.
// A fake indexedDB counts opens and closes; the probe drives keep() and clearToken().
import { test, beforeEach, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import { keep } from '../src/data/snapshot.ts';
import { clearToken } from '../src/api/transport.ts';
import { paths } from '../src/api/generated.ts';

const g = globalThis as Record<string, unknown>;
let opened = 0;
let closed = 0;
let savedIndexedDB: unknown;
let savedLocation: unknown;

function fakeIndexedDB() {
  return {
    open() {
      opened++;
      const req: Record<string, unknown> = {};
      const db = {
        createObjectStore() {},
        close() {
          closed++;
        },
        transaction() {
          const tx: Record<string, unknown> & { objectStore?: () => unknown } = {};
          tx.objectStore = () => ({
            put() {
              const r: Record<string, unknown> = {};
              setTimeout(() => {
                (r.onsuccess as () => void)?.();
                (tx.oncomplete as () => void)?.();
              }, 0);
              return r;
            },
            delete() {
              const r: Record<string, unknown> = {};
              setTimeout(() => {
                (r.onsuccess as () => void)?.();
                (tx.oncomplete as () => void)?.();
              }, 0);
              return r;
            },
          });
          return tx;
        },
      };
      req.result = db;
      setTimeout(() => {
        (req.onupgradeneeded as () => void)?.();
        (req.onsuccess as () => void)?.();
      }, 0);
      return req;
    },
  };
}

async function settle() {
  for (let i = 0; i < 20; i++) await new Promise<void>((r) => setImmediate(r));
}

beforeEach(() => {
  opened = 0;
  closed = 0;
  savedIndexedDB = g.indexedDB;
  savedLocation = g.location;
  g.indexedDB = fakeIndexedDB();
  g.location = { origin: 'https://core.example' };
});

afterEach(() => {
  g.indexedDB = savedIndexedDB;
  g.location = savedLocation;
});

test('a snapshot write closes the database connection it opened once its transaction commits', { todo: 'data/snapshot.ts db() never calls close(); each Now read leaves an open IndexedDB connection' }, async () => {
  await keep(paths.status(), { ok: true }, 1);
  await settle();
  assert.equal(closed, opened);
});

test('a token write or delete closes the database connection it opened', { todo: 'api/transport.ts store() never calls close(); every token read and write leaves an open connection' }, async () => {
  await clearToken();
  await settle();
  assert.equal(closed, opened);
});
