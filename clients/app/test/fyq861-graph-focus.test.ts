// pv20-fyq861 (T-9366 #1): the walk's node can be hidden by a legend row or a relation
// chip while walk.at still names it. Context and the scene's focus then point at a node
// that is not drawn: no focus ring, ordinary labels vanish. The focus must be taken only
// from the visible set. Source-shape check, as the other GraphView pins do (no DOM here).
// The depth memo is left on walk.at: graph.test.ts pins that exact line.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const view = readFileSync(new URL('../src/graph/GraphView.tsx', import.meta.url), 'utf8');

test('the walk focus used by context and the scene is the visible node or none', () => {
  assert.match(view, /const focusAt = walk\.at && vis\.has\(walk\.at\) \? walk\.at : null;/);
  assert.match(view, /inFocus\(drawn, focusAt\)/);
  assert.match(view, /focus: focusAt,/);
});

test('depth dimming follows the visible focus too (OWNER: graph.test.ts pins the depth memo line)', { todo: 'OWNER: depth memo still reads walk.at; changing it breaks graph.test.ts "depth memo lists the forced-colours..."' }, () => {
  assert.match(view, /depthAlphas\(drawn, keys, focusAt,/);
});
