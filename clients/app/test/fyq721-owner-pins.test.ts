import { test } from 'node:test';
import assert from 'node:assert/strict';
import { staleBy } from '../src/data/invalidation.ts';

// OWNER: invalidation-gaps18.test.ts pins that a subject with no id maps {id} to ''
// (stale('/v1/plans/') is true). Dropping every {id} match for an empty id is the
// fix the review asks for; it needs the owner to rule on it first.
test('OWNER xfail: a subject without an id makes no {id} read stale', { todo: 'OWNER: pinned by invalidation-gaps18' }, () => {
  assert.equal(staleBy({ event: 'x', data: { subject: { kind: 'execution' } } })('/v1/executions/abc'), false);
});
