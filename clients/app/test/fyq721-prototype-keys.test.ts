import { test } from 'node:test';
import assert from 'node:assert/strict';
import { recentDecisions } from '../src/state/now.ts';
import { usageText } from '../src/state/present.ts';

test('an inherited decision name reads as the raw text, never as a function', () => {
  const approvals = [{ id: 'apr_1', decision: 'constructor', decided_at: '2026-12-01T00:00:00Z', mission_id: 'msn_1' }];
  const [d] = recentDecisions(approvals as never, [], []);
  assert.equal(typeof d.words, 'string');
  assert.equal(d.words, 'constructor');
});

test('a usage window named __proto__ gets no reset time it was never sent', () => {
  const u = JSON.parse('{"windows":{"__proto__":5},"resets_at":{}}');
  assert.equal(usageText(u).includes('resets'), false);
});
