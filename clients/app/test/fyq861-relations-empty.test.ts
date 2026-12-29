// pv20-fyq861 (T-9364 #6): when the chosen relationship filter matches no edge (the edge
// vanished on a re-read), the panel rendered a bare empty list and said nothing. The
// empty state must say so. The way back to All is an open owner question (see the
// PREMISE pin in relations-view-gaps18.test.ts), so no button is added here.
// Source-shape check, as the other Relations pins do.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const relations = readFileSync(new URL('../src/components/Relations.tsx', import.meta.url), 'utf8');

test('a filter that matches no edge says so', () => {
  assert.ok(relations.includes('{shown.length ? null : <Empty>No “{only}” relationships here.</Empty>}'), 'no empty state for a filter with no rows');
});
