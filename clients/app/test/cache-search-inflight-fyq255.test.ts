// pv20-fyq255: a search read whose fetch is still in flight when its last listener
// leaves. data/cache.ts subscribe() evicts a search entry on that unsubscribe, but
// the completing fetch then calls set(path), which runs entry(path) and recreates
// the evicted entry, so the abandoned answer is kept. Resubscribing creates a fresh
// entry, and the old answer can land on it and overwrite a newer one. Same harness
// as cache-inflight-gaps.test.ts.
import { test, beforeEach, afterEach, mock } from 'node:test';
import assert from 'node:assert/strict';
import { register } from 'node:module';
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
const load = (): Promise<Cache> => import(`../src/data/cache.ts?fresh=${++instances}`) as Promise<Cache>;

async function settle() {
  for (let i = 0; i < 50; i++) await new Promise<void>((r) => setImmediate(r));
}

function deferred<T>() {
  let resolve!: (v: T) => void;
  const promise = new Promise<T>((a) => {
    resolve = a;
  });
  return { promise, resolve };
}

const noop = () => undefined;
const Q = '/v1/search?q=fyq255-probe';

beforeEach(() => {
  mock.timers.enable({ apis: ['setTimeout'] });
});

afterEach(() => {
  mock.timers.reset();
});

test('a search abandoned while its fetch is in flight is not kept when the answer lands', async () => {
  const { store } = await load();
  const answer = deferred<unknown>();
  const send: Send = async <T>(): Promise<T> => (await answer.promise) as T;
  store.configure(send);

  const off = store.subscribe(Q, noop); // the user types a query
  off(); // the next keystroke replaces it: nobody shows this search any more
  answer.resolve('hits');
  await settle();

  assert.equal(store.snapshot(Q).data, undefined);
});

test('an answer for an earlier subscription does not overwrite a newer one', async () => {
  const { store } = await load();
  const old = deferred<unknown>();
  const fresh = deferred<unknown>();
  let calls = 0;
  const send: Send = async <T>(): Promise<T> =>
    (++calls === 1 ? await old.promise : await fresh.promise) as T;
  store.configure(send);

  const off = store.subscribe(Q, noop);
  off();
  store.subscribe(Q, noop); // shown again: a second read goes out
  fresh.resolve('new');
  await settle();
  old.resolve('old'); // the first read answers last
  await settle();

  assert.equal(store.snapshot(Q).data, 'new');
});
