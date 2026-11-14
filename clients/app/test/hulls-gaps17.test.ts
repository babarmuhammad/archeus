// T-1569: the project hulls in graph/render.ts (136-187): the padded circles,
// the members at any depth, the skips and the focus flag, and the monotone-chain
// hull through hulls(). Pure geometry: a Model from build(), no canvas, no DOM.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { lookOf, radiusOf } from '../src/graph/encoding.ts';
import { build, keyOf, type GraphData, type Ref } from '../src/graph/model.ts';
import { HULL_PAD, hulls, type Scene } from '../src/graph/render.ts';
import type { Point } from '../src/graph/layout.ts';

const P: Ref = { kind: 'project', id: 'p1' };
const M: Ref = { kind: 'file', id: 'm1' };
const G: Ref = { kind: 'file', id: 'g1' };
const Q: Ref = { kind: 'file', id: 'q1' };

const DATA: GraphData = {
  nodes: [
    { ...P, label: 'project' },
    { ...M, label: 'child', parent: P },
    { ...G, label: 'grandchild', parent: M },
    { ...Q, label: 'unrelated' },
  ],
  edges: [],
};

const kP = keyOf(P);
const kM = keyOf(M);
const kG = keyOf(G);
const kQ = keyOf(Q);
const model = build(DATA);

type In = Pick<Scene, 'model' | 'keys' | 'pos' | 'focus'>;

const scene = (pos: [string, Point][], keys: string[] = [kP, kM, kG], focus: string | null = null): In => ({
  model,
  keys,
  pos: new Map(pos),
  focus,
});

const rad = (kind: string) => radiusOf(lookOf(kind).shape) + HULL_PAD;

const bbox = (pts: Point[]) => ({
  minX: Math.min(...pts.map((p) => p.x)),
  maxX: Math.max(...pts.map((p) => p.x)),
  minY: Math.min(...pts.map((p) => p.y)),
  maxY: Math.max(...pts.map((p) => p.y)),
});

const near = (actual: number, expected: number) => assert.ok(Math.abs(actual - expected) < 1e-9, `${actual} != ${expected}`);

test('test_hull_pad_is_six', () => {
  assert.equal(HULL_PAD, 6);
});

test('test_collapsed_project_no_hull', () => {
  assert.deepEqual(hulls(scene([[kP, { x: 0, y: 0 }]], [kP])), []);
});

test('test_endpoint_project_skipped', () => {
  const endpoint = build({ nodes: [{ ...P, label: 'project', endpoint: true }, { ...M, label: 'child', parent: P }], edges: [] });
  const pos = new Map<string, Point>([
    [kP, { x: 0, y: 0 }],
    [kM, { x: 50, y: 0 }],
  ]);
  assert.deepEqual(hulls({ model: endpoint, keys: [kP, kM], pos, focus: null }), []);
});

test('test_member_at_any_depth', () => {
  const out = hulls(scene([[kP, { x: 0, y: 0 }], [kM, { x: 100, y: 0 }], [kG, { x: 200, y: 0 }]]));
  assert.equal(out.length, 1);
  near(bbox(out[0].pts).maxX, 200 + rad('file'));
});

test('test_focused_flag', () => {
  const pos: [string, Point][] = [[kP, { x: 0, y: 0 }], [kM, { x: 100, y: 0 }], [kG, { x: 200, y: 0 }], [kQ, { x: 300, y: 0 }]];
  const keys = [kP, kM, kG, kQ];
  const focused = (focus: string | null) => hulls(scene(pos, keys, focus))[0].focused;
  assert.equal(focused(kP), true, 'the project');
  assert.equal(focused(kM), true, 'a member');
  assert.equal(focused(kG), true, 'a member at depth');
  assert.equal(focused(kQ), false, 'an unrelated node');
  assert.equal(focused(null), false, 'no focus');
});

test('test_bounding_box_from_padded_circles', () => {
  const out = hulls(scene([[kP, { x: 0, y: 0 }], [kM, { x: 50, y: 0 }]], [kP, kM]));
  const b = bbox(out[0].pts);
  const rP = rad('project');
  const rM = rad('file');
  near(b.minX, Math.min(-rP, 50 - rM));
  near(b.maxX, Math.max(rP, 50 + rM));
  near(b.minY, -Math.max(rP, rM));
  near(b.maxY, Math.max(rP, rM));
});

test('test_hull_is_counter_clockwise', () => {
  const pts = hulls(scene([[kP, { x: 0, y: 0 }], [kM, { x: 100, y: 0 }], [kG, { x: 200, y: 0 }]]))[0].pts;
  assert.ok(pts.length >= 3);
  let area2 = 0;
  for (let i = 0; i < pts.length; i++) {
    const a = pts[i];
    const b = pts[(i + 1) % pts.length];
    area2 += a.x * b.y - b.x * a.y;
  }
  assert.ok(area2 > 0, `signed area ${area2}`);
});

test('test_member_without_position_skipped', () => {
  const out = hulls(scene([[kP, { x: 0, y: 0 }], [kG, { x: 200, y: 0 }]]));
  assert.equal(out.length, 1);
  near(bbox(out[0].pts).minX, Math.min(-rad('project'), 200 - rad('file')));
  near(bbox(out[0].pts).maxX, 200 + rad('file'));
});

test('test_no_keys_no_hulls', () => {
  assert.deepEqual(hulls(scene([[kP, { x: 0, y: 0 }]], [])), []);
});

test('test_project_without_position_still_hulled', () => {
  const out = hulls(scene([[kM, { x: 50, y: 0 }]], [kP, kM]));
  assert.equal(out.length, 1);
  const b = bbox(out[0].pts);
  near(b.minX, 50 - rad('file'));
  near(b.maxX, 50 + rad('file'));
});
