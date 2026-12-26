// pv20-fyq861 (T-9364 #3): a path subscribed before store.configure() lost its only
// fetch, because subscribe() reads while send is still null and fetch() returns.
// configure() must re-arm the subscribed paths. Loader stands in for react as in cache-gaps.
import { test, mock } from 'node:test';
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
const load = (): Promise<Cache> => import(`../src/data/cache.ts?fyq861=${++instances}`) as Promise<Cache>;

async function settle() {
  for (let i = 0; i < 50; i++) await new Promise<void>((r) => setImmediate(r));
}

function fakeSend(answer: (path: string) => Promise<unknown>) {
  const reads: string[] = [];
  const send: Send = async <T>(_method: string, path: string): Promise<T> => {
    reads.push(path);
    return (await answer(path)) as T;
  };
  return { send, reads };
}

const noop = () => undefined;

test('a path subscribed before configure is read once configure arrives', async () => {
  mock.timers.enable({ apis: ['setTimeout'] });
  try {
    const { store } = await load();
    const path = '/v1/fyq861/subscribed-first';
    store.subscribe(path, noop);
    await settle();
    const { send, reads } = fakeSend(async () => 'v1');
    store.configure(send);
    await settle();
    assert.deepEqual(reads, [path]);
    assert.equal(store.snapshot(path).data, 'v1');
  } finally {
    mock.timers.reset();
  }
});
