// fyq565: the chat approval card in Now refuses on refuse_eligible ?? eligible and
// approves on eligible, so an expired pending approval still offers Reject.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const src = readFileSync(new URL('../src/surfaces/Now.tsx', import.meta.url), 'utf8');

test('the chat Reject is gated by the refusal check, not the approve check', () => {
  assert.match(src, /a\.refuse_eligible \?\? a\.eligible/);
});

test('the closed message for approving does not claim the approval cannot be decided', () => {
  assert.doesNotMatch(src, /!a\.eligible \? `Not decidable now/);
});
