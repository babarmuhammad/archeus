// The path matcher behind staleBy (data/invalidation.ts 12-32) and the relation
// read rule (data/rules.ts 70-74). The relation knowledge pattern must match the list read '/v1/knowledge'.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { RULES, staleBy } from '../src/data/invalidation.ts';

const frame = (kind?: string, id?: string) => ({ event: 'x', data: { subject: { kind, id } } });

test('a pattern ending ** matches any rest of the path, query included', () => {
  assert.equal(staleBy(frame('feedback', 'f1'))('/v1/knowledge?project=p'), true);
  assert.equal(staleBy(frame('feedback', 'f1'))('/v1/knowledge'), true);
});

test('a pattern without ** matches the path or the path with a query, and nothing longer', () => {
  const stale = staleBy(frame('account', 'acc_1'));
  assert.equal(stale('/v1/accounts'), true);
  assert.equal(stale('/v1/accounts?x=1'), true);
  assert.equal(stale('/v1/accountsX'), false);
});

test('{id} is replaced by the subject id, and the id is escaped', () => {
  const stale = staleBy(frame('plan', 'pln.1'));
  assert.equal(stale('/v1/plans/pln.1'), true);
  assert.equal(stale('/v1/plans/plnX1'), false);
});

test('* matches one path segment, not a slash', () => {
  // The card's example rule '/v1/tasks/*/executions' is not at tip; task has
  // '/v1/tasks/{id}/executions' and '/v1/missions/*/plan', used here for the * form.
  const stale = staleBy(frame('task', 'tsk_1'));
  assert.equal(stale('/v1/missions/m1/plan'), true);
  assert.equal(stale('/v1/missions/m1/x/plan'), false);
});

test('a frame with no subject, or an unknown kind, makes nothing stale', () => {
  assert.equal(staleBy({ event: 'x' })('/v1/attention'), false);
  assert.equal(staleBy(frame(undefined, 'x'))('/v1/attention'), false);
  assert.equal(staleBy(frame('no_such_kind', 'x'))('/v1/attention'), false);
});

test('a subject kind with an empty rule makes nothing stale', () => {
  for (const kind of ['model', 'execution_node']) {
    assert.equal(RULES[kind].length, 0, kind);
    for (const p of ['/v1/attention', '/v1/digest', '/v1/world/graph']) assert.equal(staleBy(frame(kind, 'x'))(p), false, `${kind} ${p}`);
  }
});

test('a subject without an id substitutes the empty string for {id}', () => {
  const stale = staleBy(frame('plan'));
  assert.equal(stale('/v1/plans/'), true);
  assert.equal(stale('/v1/plans/pln_1'), false);
});

test('an explicit empty-string id makes nothing stale, id-free rules included', () => {
  for (const [kind, path] of [['plan', '/v1/plans/'], ['plan', '/v1/missions/m1/plan'], ['relation', '/v1/knowledge']]) {
    assert.equal(staleBy(frame(kind, ''))(path), false, `${kind} ${path}`);
  }
});

test('the relation rule reads the graph, the knowledge item and the trace', () => {
  assert.deepEqual(RULES.relation, ['/v1/world/graph**', '/v1/knowledge**', '/v1/missions/*/trace']);
});

test('the knowledge item a relation frame names is stale', () => {
  assert.equal(staleBy(frame('relation', 'rel_1'))('/v1/knowledge/kno_1'), true);
});

test('a relation frame makes the knowledge list stale', () => {
  assert.equal(staleBy(frame('relation', 'rel_1'))('/v1/knowledge?project=p'), true);
});

test('no rule uses the slash-form knowledge pattern that misses the list read', () => {
  const slashKnowledge = Object.entries(RULES)
    .filter(([, patterns]) => patterns.some((p) => p.startsWith('/v1/knowledge/')))
    .map(([kind]) => kind);
  assert.deepEqual(slashKnowledge, []);
});

test('the other slash-form rules match their own list reads', () => {
  assert.equal(staleBy(frame('repository', 'rep_1'))('/v1/repositories/rep_1/graph'), true);
  assert.equal(staleBy(frame('repository_inspection', 'ins_1'))('/v1/repositories/rep_1/inspections'), true);
  assert.equal(staleBy(frame('message', 'msg_1'))('/v1/conversations/cnv_1/messages'), true);
  assert.equal(staleBy(frame('principal', 'prn_1'))('/v1/accounts'), true);
});

test('the rules in RULES are the generator source tokens/invalidation.json', () => {
  const json = JSON.parse(readFileSync(new URL('../tokens/invalidation.json', import.meta.url), 'utf8')) as { rules: unknown };
  assert.deepEqual(RULES, json.rules);
});
