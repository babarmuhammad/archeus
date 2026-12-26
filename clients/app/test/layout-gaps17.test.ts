// T-1565: the seeded PRNG, the FNV-1a hash and the layout pass's head (graph/layout.ts
// 14-120): one key, the top-level ring, the fixed positions, unknown links and
// determinism. Pure math; no clock, no DOM.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { hash, layout, prng, type LayoutInput } from '../src/graph/layout.ts';

const fnv1a = (s: string): number => {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 16777619);
  return h >>> 0;
};

const flat: LayoutInput = { keys: [], parentOf: () => null, radius: () => 36, links: [], seed: 'x' };

test('prng(7) repeats its five values and every value is in [0, 1)', () => {
  const a = prng(7);
  const b = prng(7);
  const xs = Array.from({ length: 5 }, () => a());
  assert.deepEqual(xs, Array.from({ length: 5 }, () => b()));
  for (const x of xs) assert.ok(x >= 0 && x < 1, String(x));
});

test('prng seeds 1 and 2 differ on the first draw', () => {
  assert.notEqual(prng(1)(), prng(2)());
});

test('hash is FNV-1a: the offset basis for the empty string, unsigned 32-bit otherwise', () => {
  assert.equal(hash(''), 2166136261);
  for (const s of ['a', 'mission:msn_1', 'archeus focus key']) {
    const h = hash(s);
    assert.equal(h, fnv1a(s), s);
    assert.ok(Number.isInteger(h) && h >= 0 && h <= 0xffffffff, s);
  }
});

test('one key with no links or parents sits at the origin', () => {
  const out = layout({ ...flat, keys: ['a'], seed: 'a' });
  assert.deepEqual([...out], [['a', { x: 0, y: 0 }]]);
});

test('two top-level keys sit on the 160 ring at opposite ends', () => {
  const out = layout({ ...flat, keys: ['a', 'b'], seed: 'a' });
  assert.deepEqual(out.get('a'), { x: 160, y: 0 });
  const b = out.get('b')!;
  assert.ok(Math.abs(b.x + 160) < 1e-9, String(b.x));
  assert.ok(Math.abs(b.y) < 1e-9, String(b.y));
});

test('a previous position and a pinned position both stay fixed after all iterations', () => {
  const out = layout({
    ...flat,
    keys: ['a', 'b', 'c'],
    prev: new Map([
      ['a', { x: 5, y: 6 }],
      ['b', { x: -40, y: 9 }],
    ]),
    pinned: new Set(['b']),
    seed: 'a',
  });
  assert.deepEqual(out.get('a'), { x: 5, y: 6 });
  assert.deepEqual(out.get('b'), { x: -40, y: 9 });
  assert.equal(out.size, 3);
});

test('a link to a key that has no position is skipped', () => {
  const out = layout({ ...flat, keys: ['a', 'b'], links: [['a', 'ghost']], seed: 'a' });
  assert.deepEqual([...out.keys()].sort(), ['a', 'b']);
  for (const p of out.values()) assert.ok(Number.isFinite(p.x) && Number.isFinite(p.y));
});

test('the same input gives the same layout twice (six nodes, two trees)', () => {
  const parents: Record<string, string> = { a1: 't1', a2: 't1', b1: 't2', b2: 't2' };
  const inp: LayoutInput = {
    keys: ['t1', 't2', 'a1', 'a2', 'b1', 'b2'],
    parentOf: (k) => parents[k] ?? null,
    radius: () => 36,
    links: [['t1', 'a1'], ['t2', 'b1']],
    seed: 't1',
  };
  assert.deepEqual(layout(inp), layout(inp));
});

test('no keys gives an empty map', () => {
  assert.deepEqual(layout(flat), new Map());
});

test('a parent key missing from keys throws (latent: layout.ts:96, unreachable from GraphView)', () => {
  const inp: LayoutInput = { ...flat, keys: ['c'], parentOf: () => 'ghost', seed: 'c' };
  assert.throws(() => layout(inp), TypeError);
});
