// T-9787 #6 (owner Q397): "What does this affect?" crosses only live relations; an edge Core
// marks inactive must not carry the search to the object behind it.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { allExpanded, build, impactOf, keyOf, lifted, visible, type GraphData } from '../src/graph/model.ts';

const A = { kind: 'project', id: 'prj_a' };
const B = { kind: 'knowledge_item', id: 'kn_b' };

const edge = (inactive: boolean) => ({
  id: 'relations.supersedes|kn_b|prj_a', from: B, to: A, field: 'relations.supersedes', rel: 'supersedes', tier: 'EXTRACTED', inactive, structural: false,
});

function reach(inactive: boolean) {
  const DATA: GraphData = { nodes: [{ ...A, label: 'Atlas' }, { ...B, label: 'Use bars' }], edges: [edge(inactive)] };
  const m = build(DATA);
  const vis = visible(m, allExpanded(m));
  return impactOf(m, vis, lifted(m, vis), keyOf(B)).steps;
}

test('impact crosses a live recorded relation and not an inactive one', () => {
  assert.equal(reach(false).has(keyOf(A)), true, 'control: a live relation is crossed');
  assert.equal(reach(true).has(keyOf(A)), false, 'an inactive relation is not crossed');
});
