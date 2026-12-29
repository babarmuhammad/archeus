// Round 52 probes for the Qwen T-2238 client graph review. Each asserts the correct
// behaviour; `todo` keeps a probe that is still failing out of the red run until its fix lands.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { attrsText } from '../src/graph/encoding.ts';
import { allExpanded, build, keyOf, lifted, visible, type GraphData } from '../src/graph/model.ts';
import { edgeWords } from '../src/graph/relations.ts';
import { recede } from '../src/graph/render.ts';
import { ALPHA } from '../src/state/tokens.ts';

const view = readFileSync(new URL('../src/graph/GraphView.tsx', import.meta.url), 'utf8');

test('finding 2: the relationship chips stay rendered while a chip filter is set', () => {
  assert.ok(/\{rels\.length > 1 \|\| only \? \(/.test(view), 'the chip group is hidden while a chip filter is set');
});

test('finding 4: an unknown edge tier recedes like no tier, not like a suggested edge', () => {
  const focus = keyOf({ kind: 'mission', id: 'm1' });
  const other = keyOf({ kind: 'task', id: 't1' });
  assert.equal(recede({ focus, opaque: false }, { a: focus, b: other, tier: 'HEURISTIC' }), 1);
});

test('finding 5: a relations edge with no rel names its field, not the word "undefined"', () => {
  assert.equal(edgeWords('relations.x', true, undefined), 'relations.x');
  assert.doesNotMatch(edgeWords('relations.x', false, null), /undefined|null/);
});

test('finding 6: a non-numeric eliminated attribute adds no count line', () => {
  assert.doesNotMatch(attrsText({ eliminated: 'three' }), /NaN/);
  assert.doesNotMatch(attrsText({ eliminated: true }), /eliminated/);
  assert.equal(attrsText({ eliminated: 2 }), '2 eliminated');
});

test('finding 8: a string edge count is read as a number when bundled', () => {
  const data = {
    nodes: [
      { kind: 'task', id: 't1', label: 'T1' },
      { kind: 'mission', id: 'm1', label: 'M1' },
    ],
    edges: [
      { id: 'e1', from: { kind: 'task', id: 't1' }, to: { kind: 'mission', id: 'm1' }, field: 'tasks.mission_id', count: '2' },
      { id: 'e2', from: { kind: 'task', id: 't1' }, to: { kind: 'mission', id: 'm1' }, field: 'tasks.mission_id', count: '2' },
    ],
  } as unknown as GraphData;
  const m = build(data);
  const drawn = lifted(m, visible(m, allExpanded(m)));
  assert.equal(drawn.length, 1);
  assert.equal(drawn[0].count, 4);
});

test('finding 10: the truncated status line is shown only when something is hidden', () => {
  assert.ok(/\{data\.truncated && hiddenCount > 0 \? </.test(view), 'the status line shows for a truncated read with nothing hidden');
});

test('finding 7 (owner question): the per-focus position cache is bounded', () => {
  assert.ok(/const MAX_PATHS = 20\b/.test(view), 'no cap constant for the per-focus position cache');
  assert.ok(/remember\(POSITIONS, path, merged\)/.test(view), 'POSITIONS is written through the capped helper');
  assert.ok(/remember\(PINS, path, next\)/.test(view), 'PINS is written through the capped helper');
});

test('recede keeps a recorded edge of the focus at full strength', () => {
  const focus = keyOf({ kind: 'mission', id: 'm1' });
  assert.equal(recede({ focus, opaque: false }, { a: focus, b: keyOf({ kind: 'task', id: 't1' }), tier: 'EXTRACTED' }), 1);
  assert.equal(ALPHA['alpha-recede'] < 1, true);
});
