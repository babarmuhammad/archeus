// pv20-fyq92: Inspector looked the kind up in PATH with a plain index, so a kind
// that names an Object.prototype member (`__proto__`) passed the "no view" test
// and RowInspector called Object.prototype as a function during render. The
// hash decoder passes any kind through, so the guard must be an own-property check.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { parse } from '../src/nav/destinations.ts';

const inspector = readFileSync(new URL('../src/surfaces/Inspector.tsx', import.meta.url), 'utf8');

test('the hash decoder passes an Object prototype member through as an object kind', () => {
  assert.deepEqual(parse('#/o/__proto__/x'), { view: 'object', kind: '__proto__', id: 'x', tab: undefined, under: 'now' });
});

test('the inspector tests a kind for its own entry in PATH, never an inherited one', () => {
  assert.match(inspector, /if \(!Object\.hasOwn\(PATH, kind\)\)/);
  assert.doesNotMatch(inspector, /if \(!PATH\[kind\]\)/);
});
