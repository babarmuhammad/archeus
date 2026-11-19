// Server-supplied kind, tier and field names are looked up in plain-object
// tables: a name such as `constructor` must read as unknown, not as a built-in.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { DASH, dashOf, lookOf } from '../src/graph/encoding.ts';
import { build, type GraphData } from '../src/graph/model.ts';
import { mirrorRows } from '../src/graph/mirror.ts';
import { layout } from '../src/graph/layout.ts';
import { edgeWords, tierOf } from '../src/graph/relations.ts';

const INHERITED = ['constructor', '__proto__', 'toString'];

test('lookOf gives an endpoint look for an inherited kind name', { skip: "fyq125 probe, known failure: lookOf(constructor).shape is undefined (ENCODING inherited); expected endpoint" }, () => {
  for (const kind of INHERITED) assert.equal(lookOf(kind).shape, 'endpoint', kind);
});

test('dashOf gives the solid dash for an inherited tier name', { skip: "fyq125 probe, known failure: dashOf(constructor) is undefined (DASH[TIER_STYLE] inherited); expected []" }, () => {
  for (const tier of INHERITED) assert.deepEqual(dashOf(tier), DASH.solid, tier);
});

test('edgeWords falls back to the field name for an inherited field name', { skip: "fyq125 probe, known failure: edgeWords(constructor) is undefined (EDGE_WORDS inherited); expected the field name" }, () => {
  for (const field of INHERITED) assert.equal(edgeWords(field, true), field, field);
});

test('tierOf reads an inherited tier name as no tier', { skip: "fyq125 probe, known failure: tierOf({tier:'constructor'}) returns 'constructor' (in operator); expected null" }, () => {
  for (const tier of INHERITED) assert.equal(tierOf({ tier }), null, tier);
});

test('the mirror never prints a built-in function for an inherited tier', { skip: "fyq125 probe, known failure: mirror text contains the built-in function source for tier constructor" }, () => {
  const data = {
    nodes: [
      { kind: 'mission', id: 'm1', label: 'M1' },
      { kind: 'task', id: 't1', label: 'T1' },
    ],
    edges: [{ id: 'e1', from: { kind: 'task', id: 't1' }, to: { kind: 'mission', id: 'm1' }, field: 'tasks.mission_id', tier: 'constructor' }],
  } as unknown as GraphData;
  const text = mirrorRows(build(data)).flatMap((r) => r.edges.map((e) => e.text)).join('\n');
  assert.doesNotMatch(text, /native code|function/);
});

test('layout places every key when the parent links form a cycle', { skip: "fyq125 probe, known failure: layout throws TypeError (undefined position for a key in a parent cycle)" }, () => {
  const parent: Record<string, string> = { a: 'b', b: 'a' };
  const out = layout({ keys: ['a', 'b'], parentOf: (k) => parent[k] ?? null, radius: () => 8, links: [], seed: 's' });
  for (const k of ['a', 'b']) {
    const p = out.get(k);
    assert.ok(p && Number.isFinite(p.x) && Number.isFinite(p.y), k);
  }
});
