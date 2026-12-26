// fyq1284 (T-9427 #2, #3): a throwing frame listener must not hide the frame from the
// others (data/cache.ts Store.frame), and a throw inside an IndexedDB request must
// still close the connection and settle the promise (api/transport.ts store()).
// Loader stands in for react as in fyq861-store-configure.
import { test, beforeEach, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import { register } from 'node:module';
import { clearToken } from '../src/api/transport.ts';

type Cache = typeof import('../src/data/cache.ts');

const REACT_STUB = [
  'export const useCallback = (f) => f;',
  'export const useEffect = () => {};',
  'export const useRef = (v) => ({ current: v });',
  'export const useSyncExternalStore = () => undefined;',
].join('\n');

register(
  'data:text/javascript,' +
    encodeURIComponent(`
export async function resolve(specifier, context, next) {
  try {
    return await next(specifier, context);
  } catch (e) {
    if (specifier !== 'react') throw e;
    return { url: 'data:text/javascript,' + encodeURIComponent(${JSON.stringify(REACT_STUB)}), shortCircuit: true, format: 'module' };
  }
}`),
);

const g = globalThis as Record<string, unknown>;
let instances = 0;
const load = (): Promise<Cache> => import(`../src/data/cache.ts?fyq1284=${++instances}`) as Promise<Cache>;

test('a throwing frame listener is reported and the others still hear the frame', async () => {
  const reported: unknown[] = [];
  const savedReport = g.reportError;
  g.reportError = (e: unknown) => reported.push(e);
  try {
    const { store } = await load();
    const heard: string[] = [];
    store.onFrame(() => {
      throw new Error('first listener');
    });
    store.onFrame((f) => heard.push(f.event));
    assert.doesNotThrow(() => store.frame({ event: 'ping' }));
    assert.deepEqual(heard, ['ping']);
    assert.equal(reported.length, 1);
    assert.equal((reported[0] as Error).message, 'first listener');
  } finally {
    g.reportError = savedReport;
  }
});

let opened = 0;
let closed = 0;
let savedIndexedDB: unknown;

beforeEach(() => {
  opened = 0;
  closed = 0;
  savedIndexedDB = g.indexedDB;
  // the request succeeds, then the store lookup throws inside onsuccess
  g.indexedDB = {
    open() {
      opened++;
      const req: Record<string, unknown> = {};
      req.result = {
        close() {
          closed++;
        },
        transaction() {
          return {
            objectStore() {
              throw new Error('store is gone');
            },
          };
        },
      };
      setTimeout(() => (req.onsuccess as () => void)?.());
      return req;
    },
  };
});

afterEach(() => {
  g.indexedDB = savedIndexedDB;
});

test('an IndexedDB call that throws rejects and closes the connection it opened', async () => {
  for (let i = 0; i < 3; i++) {
    const outcome = await Promise.race([
      clearToken().then(
        () => 'resolved',
        () => 'rejected',
      ),
      new Promise<string>((r) => setTimeout(() => r('hung'), 200)),
    ]);
    assert.equal(outcome, 'rejected', `call ${i + 1} must settle`);
  }
  assert.equal(opened, 3);
  assert.equal(opened - closed, 0, 'no connection may stay open');
});
