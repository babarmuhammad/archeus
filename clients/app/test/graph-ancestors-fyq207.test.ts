// ancestors() walks the parent links build() already made acyclic: a nest deeper
// than any fixed step cap must keep every ancestor, or deep nodes lose visibility.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { ancestors, build, type GraphData } from '../src/graph/model.ts';

test('ancestors keeps every ancestor of a nest deeper than 64 steps', { todo: 'fyq207 probe: 64-step cap cuts the chain' }, () => {
  const depth = 70;
  const nodes = [];
  for (let i = 0; i <= depth; i++) {
    nodes.push({ kind: 'directory', id: `d${i}`, label: `d${i}`, parent: i < depth ? { kind: 'directory', id: `d${i + 1}` } : null });
  }
  const m = build({ nodes, edges: [] } as unknown as GraphData);
  const up = ancestors(m, 'path:d0');
  assert.equal(up.length, depth);
  assert.equal(up[0], 'path:d1');
  assert.equal(up[depth - 1], `path:d${depth}`);
});
