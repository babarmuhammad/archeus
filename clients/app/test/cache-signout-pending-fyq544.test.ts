// fyq544: a read still in flight when the client signs out must not leave its entry
// pending forever (data/cache.ts fetch returned early on unauthenticated/revoked and kept
// pending:true). Same loader as cache-unauthorized-fyq292.test.ts.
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
const load = (): Promise<Cache> => import(`../src/data/cache.ts?fyq544=${++instances}`) as Promise<Cache>;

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

test('a read that lands after sign-out is not left pending', async () => {
  const { store } = await load();
  let release!: (v: string) => void;
  store.configure((() => new Promise<string>((r) => { release = r; })) as Send);
  const path = '/v1/fyq544/signout-in-flight';
  store.subscribe(path, noop);
  assert.equal(store.snapshot(path).pending, true);
  store.signal('unauthorized');
  release('v1');
  await settle();
  assert.equal(store.snapshot(path).pending, false);
  assert.equal(store.snapshot(path).data, undefined);
});
