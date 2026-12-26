// fyq557: Reject and request_changes follow the refusal check, not the approve check,
// so an expired pending approval (approve blocked, refusal allowed) can still be refused.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const src = readFileSync(new URL('../src/surfaces/Attention.tsx', import.meta.url), 'utf8');

test('Reject is disabled by the refusal check, not by the approve check', () => {
  assert.match(src, /const notRefusable = [\s\S]*?\(a\.refuse_eligible \?\? a\.eligible\)/);
  assert.match(src, /label="Reject"[\s\S]*?disabled=\{notRefusable\}/);
  assert.doesNotMatch(src, /label="Reject"[\s\S]*?disabled=\{notEligible\}/);
});

test('request_changes is enabled by refuse_eligible', () => {
  assert.match(src, /\(approval\.refuse_eligible \?\? approval\.eligible\) \? null : 'Not decidable now\.'/);
  assert.doesNotMatch(src, /approval\.eligible \? null : 'Not decidable now\.'/);
});
