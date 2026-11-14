// The Relations list's words, rows and tiers (graph/relations.ts 21-25, 48-61,
// 83-86). Pins the current behaviour; the PREMISE test records a contract gap
// that Core does not reach today.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { edgeWords, edgeRows, tierOf, TIER_WORD, type RouteEdge } from '../src/graph/relations.ts';

const of = { kind: 'mission', id: 'msn_1' };

const edge = (from: { kind: string; id: string }, to: { kind: string; id: string }, field: string, extra: Partial<RouteEdge> = {}): RouteEdge => ({
  from,
  to,
  field,
  ...extra,
});

test('a relations.* field says its relation from both ends', () => {
  assert.equal(edgeWords('relations.depends_on', true, 'depends_on'), 'depends_on');
  assert.equal(edgeWords('relations.depends_on', false, 'depends_on'), 'depends_on (from)');
});

test('a column field has its two words, and an unknown field says itself', () => {
  assert.equal(edgeWords('missions.project_id', true), 'in project');
  assert.equal(edgeWords('missions.project_id', false), 'mission');
  assert.equal(edgeWords('no.such_field', true), 'no.such_field');
  assert.equal(edgeWords('no.such_field', false), 'no.such_field');
});

test('a column edge ignores the rel argument', () => {
  assert.equal(edgeWords('plans.mission_id', true, 'x'), 'of mission');
});

test('a structural edge is dropped before any other test', () => {
  const g = [edge(of, { kind: 'plan', id: 'pln_1' }, 'plans.mission_id', { structural: true })];
  assert.deepEqual(edgeRows(g, of), []);
});

test('an edge touching neither end is dropped; the row names the other end', () => {
  const g = [
    edge(of, { kind: 'project', id: 'prj_1' }, 'missions.project_id'),
    edge({ kind: 'project', id: 'prj_1' }, of, 'missions.project_id'),
    edge({ kind: 'plan', id: 'pln_1' }, { kind: 'task', id: 'tsk_1' }, 'tasks.plan_id'),
  ];
  assert.deepEqual(edgeRows(g, of), [
    { rel: 'in project', to: { kind: 'project', id: 'prj_1' }, field: 'missions.project_id' },
    { rel: 'mission', to: { kind: 'project', id: 'prj_1' }, field: 'missions.project_id' },
  ]);
});

test('tier and inactive are absent from a row when the edge has neither', () => {
  const row = edgeRows([edge(of, { kind: 'plan', id: 'pln_1' }, 'plans.mission_id', { tier: null, inactive: false })], of)[0];
  assert.deepEqual(Object.keys(row), ['rel', 'to', 'field']);
});

test('tierOf: no tier, empty or null is recorded; known tiers are kept', () => {
  assert.equal(tierOf({}), 'EXTRACTED');
  assert.equal(tierOf({ tier: '' }), 'EXTRACTED');
  assert.equal(tierOf({ tier: undefined }), 'EXTRACTED');
  assert.equal(tierOf({ tier: null }), 'EXTRACTED');
  assert.equal(tierOf({ tier: 'INFERRED' }), 'INFERRED');
  assert.equal(tierOf({ tier: 'AMBIGUOUS' }), 'AMBIGUOUS');
  assert.equal(TIER_WORD.INFERRED, 'suggested by Archeus');
});

test('tierOf of a tier Core does not define is null, never guessed', () => {
  assert.equal(tierOf({ tier: 'PROPOSED' }), null);
});

test('a self-loop is kept once, pointing at the object', () => {
  const rows = edgeRows([edge(of, of, 'missions.project_id')], of);
  assert.equal(rows.length, 1);
  assert.deepEqual(rows[0].to, of);
});

test('PREMISE: edgeRows copies an unknown tier unchecked; Core validates tiers on write', () => {
  // PREMISE (relations.ts:56, 83-86): the row keeps 'PROPOSED' and tierOf gives null.
  // Core's CONFIDENCE_TIERS (archeus/core/domain/entities.py:426) and the write check
  // (entities.py:539) keep it unreachable today, so this is a contract gap, not a defect.
  const row = edgeRows([edge({ kind: 'plan', id: 'pln_1' }, of, 'relations.relates_to', { rel: 'relates_to', tier: 'PROPOSED' })], of)[0];
  assert.equal(row.tier, 'PROPOSED');
  assert.equal(tierOf(row), null);
});
