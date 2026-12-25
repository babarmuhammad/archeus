// The four waits only a person can end are named in words, not "Planning asks you".
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { attentionLabel } from '../src/state/present.ts';

test('each wait has its own label', () => {
  const label = (reason_code: string) => attentionLabel({ kind: 'mission', reason_code });
  assert.equal(label('review_rejected'), 'The review rejected the result: you decide');
  assert.equal(label('stopped'), 'Stopped: resume or cancel');
  assert.equal(label('estopped'), 'Stopped by the emergency stop');
  assert.equal(label('replans_spent'), 'No replan left: resume or cancel');
  assert.equal(label('policy'), 'The policy denies this plan');
});
