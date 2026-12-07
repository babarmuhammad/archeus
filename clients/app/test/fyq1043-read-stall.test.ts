// fyq1043 (P24 S2): a read that Core or a gateway never answers pends forever,
// because the shared fetch wrapper sets no timeout. A read must fail after
// READ_TIMEOUT_MS as a network error, through the cache's failed-read path; a
// write keeps no timeout (its unknown outcome is handled by maybeApplied).
import { test, beforeEach, afterEach, mock } from 'node:test';
import assert from 'node:assert/strict';
import { register } from 'node:module';
import { sender, CoreError } from '../src/api/transport.ts';
import type { Send } from '../src/api/generated.ts';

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

type Cache = typeof import('../src/data/cache.ts');
let instances = 0;
const load = (): Promise<Cache> => import(`../src/data/cache.ts?fresh=${++instances}`) as Promise<Cache>;

const g = globalThis as Record<string, unknown>;
const realFetch = globalThis.fetch;
const P = '/v1/status';
const TIMEOUT = { timeout: 5000 }; // a red run fails here instead of hanging

// a gateway that holds the connection open: the request ends only when its signal aborts
const stalled = () => (_url: string, init: RequestInit) =>
  new Promise<Response>((_res, rej) =>
    init.signal?.addEventListener('abort', () => rej(new DOMException('aborted', 'AbortError'))),
  );

async function settle() {
  for (let i = 0; i < 50; i++) await new Promise<void>((r) => setImmediate(r));
}

beforeEach(() => {
  mock.timers.enable({ apis: ['setTimeout'] });
});

afterEach(() => {
  mock.timers.reset();
  g.fetch = realFetch;
});

test('a read with no answer after 30 s fails as a network error', TIMEOUT, async () => {
  g.fetch = stalled();
  const read = sender()('GET', P).catch((e: unknown) => e);
  mock.timers.tick(30_000);
  const e = await read;
  assert.ok(e instanceof CoreError);
  assert.equal(e.status, 0);
  assert.equal(e.code, 'network');
});

test('a write with no answer keeps no timeout', TIMEOUT, async () => {
  g.fetch = stalled();
  let settled = false;
  sender()('POST', '/v1/x', {}).then(
    () => (settled = true),
    () => (settled = true),
  );
  mock.timers.tick(60_000);
  await settle();
  assert.equal(settled, false);
});

test('a stalled read ends the cache pending state and is read again on the next invalidate', TIMEOUT, async () => {
  const { store } = await load();
  let calls = 0;
  const reads: string[] = [];
  const send: Send = (method, path, body) => {
    reads.push(path);
    calls++;
    return sender()(method, path, body);
  };
  g.fetch = stalled();
  store.configure(send);
  store.subscribe(P, () => undefined);
  await settle();
  mock.timers.tick(30_000);
  await settle();
  const snap = store.snapshot(P);
  assert.equal(snap.pending, false);
  assert.equal(snap.error?.code, 'network');
  store.invalidate(() => true);
  mock.timers.tick(50);
  await settle();
  assert.equal(calls, 2);
  assert.deepEqual(reads, [P, P]);
});
