// T-9404 F6: the Inspector's tab click writes the route back; the kind must be
// encoded the way the id is, or a kind holding '/' splits into two segments.
// T-9404 F8: Core's count reaches the tab title and the badge only as a safe integer.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { objectHref, parse } from '../src/nav/destinations.ts';
import { countOf, tabTitle } from '../src/state/arrival.ts';

const src = (p: string) => readFileSync(new URL(p, import.meta.url), 'utf8');

test('the tab write-back goes through objectHref, which encodes the kind', () => {
  assert.match(src('../src/App.tsx'), /location\.replace\(objectHref\(route\.kind, route\.id, t\)\)/);
});

test('an object route survives a round trip through objectHref with a slash in its kind', () => {
  const r = parse(objectHref('world/knowledge', 'object_1', 'facts'));
  assert.deepEqual(r, { view: 'object', kind: 'world/knowledge', id: 'object_1', tab: 'facts', under: 'now' });
});

test('countOf keeps only a safe positive integer and reads anything else as none', () => {
  assert.equal(countOf(3), 3);
  assert.equal(countOf(0), 0);
  assert.equal(countOf(-1), 0);
  assert.equal(countOf(1.5), 0);
  assert.equal(countOf(Number.MAX_SAFE_INTEGER + 2), 0);
  for (const raw of ['Infinity', 'abc', '0x10', true, [2], null, undefined]) assert.equal(countOf(raw), 0, String(raw));
});

test('the tab title never shows a count that is not a safe integer', () => {
  assert.equal(tabTitle(countOf('Infinity')), 'Archeus');
  assert.equal(tabTitle(countOf('0x10')), 'Archeus');
  assert.equal(tabTitle(countOf(true)), 'Archeus');
  assert.equal(tabTitle(countOf(2)), '(2) Archeus');
});

test('App takes its count through countOf before the title, the badge and the arrival read', () => {
  const app = src('../src/App.tsx');
  assert.match(app, /const count = countOf\(att\.data\?\.count\)/);
  assert.match(app, /arrival\.read\(count, att\.seq\)/);
});
