// fyq292: a signed-out (401) or self-revoked client drops the rows it holds
// (data/cache.ts signal), the twin of the TUI fix in fyq291. A network failure
// keeps them as stale (cache-gaps.test.ts). Same loader and fake send as
// cache-gaps.test.ts: the module is loaded fresh per test, react is stubbed when absent.
import { test, beforeEach, afterEach, mock } from 'node:test';
import assert from 'node:assert/strict';
import { register } from 'node:module';
import { CoreError } from '../src/api/transport.ts';
import type { Send } from '../src/api/generated.ts';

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

let instances = 0;
const load = (): Promise<Cache> => import(`../src/data/cache.ts?fyq292=${++instances}`) as Promise<Cache>;

async function settle() {
  for (let i = 0; i < 50; i++) await new Promise<void>((r) => setImmediate(r));
}

const noop = () => undefined;

beforeEach(() => {
  mock.timers.enable({ apis: ['setTimeout'] });
});

afterEach(() => {
  mock.timers.reset();
});

for (const sig of ['unauthorized', 'self_revoked'] as const) {
  test(`a ${sig} signal drops the rows held in the cache`, async () => {
    const { store } = await load();
    store.configure((async () => 'v1') as Send);
    const path = `/v1/fyq292/${sig}`;
    store.subscribe(path, noop);
    await settle();
    assert.equal(store.snapshot(path).data, 'v1');
    store.signal(sig);
    assert.equal(store.snapshot(path).data, undefined);
  });
}

test('a 401 on a re-read drops the rows and keeps the 401 as the error', async () => {
  const { store } = await load();
  let deny = false;
  store.configure((async () => {
    if (deny) throw new CoreError(401, 'unauthorized', {});
    return 'v1';
  }) as Send);
  const path = '/v1/fyq292/reread';
  store.subscribe(path, noop);
  await settle();
  deny = true;
  void store.fetch(path);
  await settle();
  const snap = store.snapshot(path);
  assert.equal(snap.data, undefined);
  assert.equal(snap.error?.status, 401);
  assert.equal(snap.pending, false);
});

// fyq448: a read sent before the 401 that completes after it must not restore rows
// on the signed-out screen (the signal cleared them; the late answer put them back).
test('a read in flight when a 401 signs the client out does not restore its rows', async () => {
  const { store } = await load();
  let release: (v: string) => void = () => undefined;
  store.configure((async (_m: string, p: string) => {
    if (p === '/v1/fyq448/slow') return new Promise<string>((r) => (release = r));
    throw new CoreError(401, 'unauthorized', {});
  }) as Send);
  const slow = '/v1/fyq448/slow';
  store.subscribe(slow, noop);
  await settle();
  store.subscribe('/v1/fyq448/denied', noop);
  await settle();
  release('v1');
  await settle();
  assert.equal(store.conn.conn, 'unauthenticated');
  assert.equal(store.snapshot(slow).data, undefined);
});
