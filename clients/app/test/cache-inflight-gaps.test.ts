// pv20-fyq71: an invalidation that lands while a read is still in flight, for a
// path nobody shows any more. data/cache.ts invalidate() drops such an entry
// outright, so the answer that arrives afterwards is stored as current and the
// frame that said it was stale is lost. Same harness as cache-gaps.test.ts.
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
const P = '/v1/status';

beforeEach(() => {
  mock.timers.enable({ apis: ['setTimeout'] });
});

afterEach(() => {
  mock.timers.reset();
});

test('a read still in flight when its path is invalidated unshown is read again when shown next', { todo: 'cache.ts invalidate() deletes an unlistened entry that has a fetch in flight; the late answer is then kept as current' }, async () => {
  const { store } = await load();
  const first = deferred<unknown>();
  const reads: string[] = [];
  let calls = 0;
  const send: Send = async <T>(_m: string, path: string): Promise<T> => {
    reads.push(path);
    return ((++calls === 1 ? await first.promise : 'new')) as T;
  };
  store.configure(send);

  const off = store.subscribe(P, noop); // read #1 goes out and is still in flight
  off(); // the screen moves on
  store.invalidate(() => true); // a frame says the path is stale
  mock.timers.tick(50); // the batch runs; nobody listens, so the entry is dropped
  first.resolve('old'); // the read that went out before the frame answers now
  await settle();

  store.subscribe(P, noop); // the screen comes back
  await settle();

  assert.deepEqual(reads, [P, P]);
  assert.equal(store.snapshot(P).data, 'new');
});
