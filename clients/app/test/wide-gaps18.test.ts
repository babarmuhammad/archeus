// The window-width rule (graph/wide.ts 1-23): the constants, isWide against a
// stubbed matchMedia, and the useWide source. wide.ts imports react, which this
// suite never renders; a loader hook stands in for react where it is not installed.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { register } from 'node:module';
import { fileURLToPath } from 'node:url';

const REACT_STUB = 'export const useSyncExternalStore = () => undefined;';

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

const { isWide, useWide, MIN_WIDTH, MAP_MIN_WIDTH } = await import('../src/graph/wide.ts');

const lines = readFileSync(fileURLToPath(new URL('../src/graph/wide.ts', import.meta.url)), 'utf8')
  .split('\n')
  .map((l) => l.trim());

type Globals = { matchMedia?: (q: string) => unknown };
const g = globalThis as unknown as Globals;

function withMatchMedia<T>(stub: ((q: string) => unknown) | undefined, body: () => T): T {
  const saved = g.matchMedia;
  if (stub) g.matchMedia = stub;
  else delete g.matchMedia;
  try {
    return body();
  } finally {
    if (saved) g.matchMedia = saved;
    else delete g.matchMedia;
  }
}

function fakeMatchMedia(matchesFor: (q: string) => boolean, seen: string[] = []) {
  return (q: string) => {
    seen.push(q);
    return { matches: matchesFor(q), media: q, addEventListener() {}, removeEventListener() {} };
  };
}

test('the thresholds are 600 px for the view and 1000 px for the live map', () => {
  assert.equal(MIN_WIDTH, 600);
  assert.equal(MAP_MIN_WIDTH, 1000);
});

test('with no matchMedia the window is wide', () => {
  withMatchMedia(undefined, () => {
    assert.equal(isWide(), true);
    assert.equal(isWide(MAP_MIN_WIDTH), true);
  });
});

test('the default query is min-width 600 px', () => {
  const seen: string[] = [];
  withMatchMedia(fakeMatchMedia(() => true, seen), () => isWide());
  assert.deepEqual(seen, ['(min-width: 600px)']);
});

test('an explicit minimum passes through to the query and its matches', () => {
  const stub = fakeMatchMedia((q) => q === '(min-width: 1000px)');
  withMatchMedia(stub, () => {
    assert.equal(isWide(1000), true);
    assert.equal(isWide(600), false);
  });
});

test('a query whose matches is false is narrow, never inverted', () => {
  withMatchMedia(fakeMatchMedia(() => false), () => assert.equal(isWide(), false));
});

test('useWide reads the same rule as isWide for its snapshot', () => {
  assert.equal(typeof useWide, 'function');
  assert.equal(lines[20], '() => isWide(min),');
});

test('useWide subscribes a change listener on the query and removes the same one', () => {
  assert.equal(lines[16], 'const q = matchMedia(`(min-width: ${min}px)`);');
  assert.equal(lines[17], "q.addEventListener('change', l);");
  assert.equal(lines[18], "return () => q.removeEventListener('change', l);");
});

test('useWide defaults its minimum to MIN_WIDTH', () => {
  assert.ok(lines.includes('export function useWide(min = MIN_WIDTH): boolean {'));
});

test('PREMISE: subscribe has no matchMedia guard, unlike isWide', () => {
  // PREMISE (wide.ts:17): subscribe calls matchMedia unguarded while isWide (wide.ts:11)
  // checks typeof matchMedia. Reachable only where the hook subscribes without a
  // matchMedia global (a test or non-browser host); real browsers define it.
  // Pins the current source; not fixed here.
  assert.ok(lines[16].startsWith('const q = matchMedia('));
  assert.ok(!lines.slice(13, 22).some((l) => l.includes('typeof')));
});
