// pv20-fyq616: small local defects from the Qwen SPA reviews T-2420 / T-2421.
// A count of 1e400 is Infinity and must not become a bundle count; two "+N"
// stubs whose parent and kind join to the same text must both stay; the
// Attention list key must not join kind and id as one string.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { allExpanded, build, keyOf, lifted, visible } from '../src/graph/model.ts';

const read = (p: string) => readFileSync(new URL(`../src/${p}`, import.meta.url), 'utf8');

const M = { kind: 'mission', id: 'msn_1' };
const T1 = { kind: 'task', id: 'tsk_1' };

test('an edge count of 1e400 (Infinity) bundles as one edge, not an infinite count', () => {
  const m = build({
    nodes: [
      { ...M, label: 'm' },
      { ...T1, label: 't', parent: M },
    ],
    edges: [{ id: 'x', from: M, to: T1, field: 'f', rel: null, tier: null, inactive: false, structural: false, count: Number('1e400') }],
  } as never);
  const drawn = lifted(m, visible(m, allExpanded(m)));
  assert.ok(drawn.length > 0);
  for (const d of drawn) assert.equal(Number.isFinite(d.count), true);
  assert.equal(drawn[0].count, 1);
});

test('two "+N" stubs whose parent and kind join to the same text are both kept', () => {
  const m = build({
    nodes: [{ ...M, label: 'm' }],
    edges: [],
    hidden: [
      { parent: { kind: 'mission', id: 'a' }, kind: 'b:session', count: 1 },
      { parent: { kind: 'mission', id: 'a:b' }, kind: 'session', count: 2 },
    ],
  } as never);
  const stubs = m.nodes.filter((n) => n.kind === 'more');
  assert.equal(stubs.length, 2);
  assert.equal(new Set(stubs.map(keyOf)).size, 2);
});

test('the Attention list key cannot collide between kind and id', () => {
  assert.match(read('surfaces/Attention.tsx'), /key=\{JSON\.stringify\(\[i\.kind, i\.ref\.id\]\)\}/);
});
