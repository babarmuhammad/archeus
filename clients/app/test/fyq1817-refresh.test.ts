/** A session event names the session, not the account whose list of outside conversations it
 *  changes (Codex, sixth delta). */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { staleBy } from '../src/data/invalidation.ts';

test('a session added or deleted elsewhere refreshes every account’s outside conversations', () => {
  const stale = staleBy({ event: 'session.registered', data: { subject: { kind: 'session', id: 'ses_1' } } });
  assert.equal(stale('/v1/accounts/acc_1/conversations'), true);
  assert.equal(stale('/v1/accounts/acc_1/conversations?q=x&offset=50'), true);
  assert.equal(stale('/v1/accounts'), false);
});
