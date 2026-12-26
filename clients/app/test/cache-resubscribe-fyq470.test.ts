// pv20-fyq470: useRead() passes an inline subscribe function, so React sees a new
// one on every render and unsubscribes and subscribes again each time. For a search
// path the unsubscribe evicts the entry and the subscribe makes a fresh empty one,
// which fetches again: one more read per render. The stand-in hooks below keep
// React's rule (a changed subscribe is unsubscribed and resubscribed) and drive the
// renders by hand, since there is no DOM here.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { register } from 'node:module';

const REACT_STUB = `
let slots = [];
let idx = 0;
const same = (a, b) => a && b && a.length === b.length && a.every((x, i) => Object.is(x, b[i]));
export const __render = (fn) => { idx = 0; return fn(); };
export const useCallback = (f, deps) => {
  const i = idx++;
  const s = slots[i];
  if (s && same(s.deps, deps)) return s.f;
  slots[i] = { f, deps };
  return f;
};
export const useEffect = () => {};
export const useRef = (v) => { const i = idx++; return (slots[i] ??= { current: v }); };
export const useSyncExternalStore = (sub, get) => {
  const i = idx++;
  const s = slots[i];
  if (!s || s.sub !== sub) {
    s?.off?.();
    slots[i] = { sub, off: sub(() => {}) };
  }
  return get();
};
`;

register(
  'data:text/javascript,' +
    encodeURIComponent(`
export async function resolve(specifier, context, next) {
  if (specifier !== 'react') return next(specifier, context);
  return { url: 'data:text/javascript,' + encodeURIComponent(${JSON.stringify(REACT_STUB)}), shortCircuit: true, format: 'module' };
}`),
);

type Stub = { __render: <T>(fn: () => T) => T };

let instances = 0;
const load = () => import(`../src/data/cache.ts?fresh=${++instances}`);

async function settle() {
  for (let i = 0; i < 50; i++) await new Promise<void>((r) => setImmediate(r));
}

const Q = '/v1/search?q=fyq470-probe';

test('a search read rendered three times is fetched once, not once per render', async () => {
  const { store, useRead } = (await load()) as typeof import('../src/data/cache.ts');
  const { __render } = (await import('react')) as unknown as Stub;
  let sends = 0;
  store.configure((async () => {
    sends++;
    return 'hits';
  }) as never);

  for (let i = 0; i < 3; i++) {
    __render(() => useRead(Q));
    await settle();
  }

  assert.equal(sends, 1);
  assert.equal(store.snapshot(Q).data, 'hits');
});
