// pv20-fyq1732: a search that lands on the focused node adds no step to go back over.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { cross, start } from '../src/graph/keys.ts';

test('crossing to the node the walk is on keeps the trail', () => {
  const w = cross(start('a'), 'b');
  assert.deepEqual(cross(w, 'b').trail, ['a']);
  assert.deepEqual(cross(w, 'c').trail, ['a', 'b']);
});
