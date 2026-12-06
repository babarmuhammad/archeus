// fyq712: a follower (or leader) that opens its stream while still `connecting` goes
// live at the same generation, so a read made before the stream opened would stay
// `current` although a commit between the read and the attach was never seen. The
// stream_open that takes connecting to live re-reads what is cached.
import { test, beforeEach, afterEach, mock } from 'node:test';
import assert from 'node:assert/strict';
import { register } from 'node:module';
import type { Send } from '../src/api/generated.ts';
import { CoreError } from '../src/api/transport.ts';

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

function fakeSend() {
  const reads: string[] = [];
  const send: Send = async <T>(_method: string, path: string): Promise<T> => {
    reads.push(path);
    return `v${reads.length}` as T;
  };
  return { send, reads };
}

const noop = () => undefined;

function deferred<T>() {
  let resolve!: (v: T) => void;
  let reject!: (e: unknown) => void;
  const promise = new Promise<T>((a, b) => {
    resolve = a;
    reject = b;
  });
  return { promise, resolve, reject };
}

beforeEach(() => {
  mock.timers.enable({ apis: ['setTimeout'] });
});

afterEach(() => {
  mock.timers.reset();
});

test('stream_open that takes connecting to live re-reads what was read before the stream opened', async () => {
  const { store } = await load();
  const { send, reads } = fakeSend();
  store.configure(send);
  const path = '/v1/fyq712/joining';
  store.subscribe(path, noop);
  await settle();
  assert.deepEqual(reads, [path]);

  store.signal('stream_open');
  mock.timers.tick(50);
  await settle();
  assert.deepEqual(reads, [path, path]);
});

test('a read made while a 401 read is in flight is not re-sent after the sign-out', async () => {
  const { store } = await load();
  const gates = [deferred<string>(), deferred<string>()];
  const reads: string[] = [];
  const send: Send = async <T>(_method: string, path: string): Promise<T> => {
    reads.push(path);
    return (await gates[reads.length - 1].promise) as T;
  };
  store.configure(send);
  const path = '/v1/fyq712/signout';
  store.subscribe(path, noop);
  store.signal('stream_open');
  gates[0].resolve('v1');
  await settle();
  void store.fetch(path);
  gates[1].reject(new CoreError(401, 'unauthorized', {}));
  await settle();
  assert.equal(store.conn.conn, 'unauthenticated');
  assert.equal(reads.length, 2);
});
