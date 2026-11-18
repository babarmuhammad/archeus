// A hash link or route test that puts an id into the fragment must encode it
// (pv20-fyq59 finding 6): an id with '/' or '%' otherwise opens another route.
// Links are built with nav/destinations.ts href() or objectHref().
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';

const HAND_BUILT = /#\/(?:world|work|o\/\w+)\/\$\{/;

test('no source builds a hash route with an unencoded id', { todo: 'World, Work, Mission, Attention, GraphView and App build #/world/${id}, #/work/${id} or #/o/<kind>/${id} by hand' }, () => {
  const src = new URL('../src/', import.meta.url);
  const offenders = readdirSync(src, { recursive: true })
    .filter((f) => /\.tsx?$/.test(f))
    .filter((f) => HAND_BUILT.test(readFileSync(new URL(f, src), 'utf8')));
  assert.deepEqual(offenders, []);
});
