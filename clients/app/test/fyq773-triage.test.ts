// fyq773: three contract fixes from the Qwen triage (keys ArrowLeft, layout pins,
// staleBy with a non-string subject id). The SSE parser is an OWNER case: fyq773-stream-owner.test.ts.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { step } from '../src/graph/keys.ts';
import { hash, layout, prng } from '../src/graph/layout.ts';
import { staleBy } from '../src/data/invalidation.ts';
import type { Drawn } from '../src/graph/model.ts';

const dr = (id: string, a: string, b: string): Drawn => ({ id, a, b, count: 1, edges: [], inactive: false, structural: false });

test('ArrowLeft onto a node whose edge is no longer drawn selects nothing', () => {
  // around('root') here is only root -> b; the walk came from 'a' over an edge that is gone
  const drawn = [dr('e2', 'b', 'root')];
  const r = step({ at: 'a', sel: 0, trail: ['root'] }, 'ArrowLeft', drawn, 'root');
  assert.equal(r.walk.at, 'root');
  assert.equal(r.walk.sel, -1);
});

test('a pinned node with no previous position stays on its seed', () => {
  // root is kept; x is the first child, seeded at phase + 0 on radius 70 + 2 * 7
  const root = { x: 300, y: -40 };
  const pos = layout({
    keys: ['root', 'x', 'y'],
    parentOf: (k) => (k === 'root' ? null : 'root'),
    radius: () => 8,
    links: [['root', 'x'], ['root', 'y']],
    seed: 'root',
    prev: new Map([['root', root], ['y', { x: 300, y: 300 }]]),
    pinned: new Set(['x']),
  });
  const phase = prng(hash('root'))() * Math.PI * 2;
  const seed = { x: root.x + 84 * Math.cos(phase), y: root.y + 84 * Math.sin(phase) };
  assert.deepEqual(pos.get('x'), seed);
});

test('a frame whose subject id is not a string touches no read', () => {
  const stale = staleBy({ event: 'x', data: { subject: { kind: 'mission', id: 7 } } });
  assert.equal(stale('/v1/missions/7'), false);
  assert.equal(stale('/v1/status'), false);
});
