import assert from 'node:assert/strict';
import { test } from 'node:test';
import { attentionLabel } from '../src/state/present.ts';

test('the three new waits of a mission are named, not "Planning asks you"', () => {
  const label = (reason_code: string) => attentionLabel({ kind: 'mission', reason_code });
  assert.equal(label('cancelled_tasks'), 'Accept the result without cancelled tasks?');
  assert.equal(label('all_cancelled'), 'Every task was cancelled');
  assert.equal(label('objections_unconfirmed'), 'No objection confirmed: you decide');
});
