// A server parent cycle must not reach layout: build() keeps parentOf a forest,
// so every key has a top ancestor and layout places it.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { build, type GraphData } from '../src/graph/model.ts';
import { layout } from '../src/graph/layout.ts';

const node = (id: string, parent: string) => ({ kind: 'mission', id, label: id, parent: { kind: 'mission', id: parent } });
const data = (nodes: object[]) => ({ nodes, edges: [] }) as unknown as GraphData;

test('build drops a parent link that closes a two-node cycle', () => {
  const m = build(data([node('a', 'b'), node('b', 'a')]));
  for (const k of ['mission:a', 'mission:b']) {
    let p = m.parentOf.get(k) ?? null;
    for (let step = 0; p && step < 4; step++) p = m.parentOf.get(p) ?? null;
    assert.equal(p, null, k);
  }
});

test('layout places every key when the parent links form a cycle', () => {
  const m = build(data([node('a', 'b'), node('b', 'a'), node('c', 'a')]));
  const keys = m.nodes.map((n) => `${n.kind}:${n.id}`);
  const out = layout({ keys, parentOf: (k) => m.parentOf.get(k) ?? null, radius: () => 8, links: [], seed: 's' });
  for (const k of keys) {
    const p = out.get(k);
    assert.ok(p && Number.isFinite(p.x) && Number.isFinite(p.y), k);
  }
});

test('build keeps a parent link that does not lead back to the node', () => {
  const m = build(data([node('a', 'b'), node('b', 'c'), node('c', 'c')]));
  assert.equal(m.parentOf.get('mission:a'), 'mission:b');
  assert.equal(m.parentOf.get('mission:b'), 'mission:c');
  assert.equal(m.parentOf.get('mission:c'), null);
});
