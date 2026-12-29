// fyq1835: a locked PIN says so, for how long and the way out; the pairing form speaks of
// admin rights only when the refusal is about the PIN.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { explain, pairingRefused } from '../src/data/commands.ts';

test('a locked PIN is said with the wait and the way out', () => {
  for (const [left, wait] of [[840, '14 minutes'], [45, '1 minute']] as const) {
    assert.equal(
      explain({ status: 429, code: 'step_up_locked', detail: { retry_after_s: left } }),
      `This client’s PIN is locked after too many wrong tries. Try again in ${wait}, or do this on the computer running Archeus.`,
    );
  }
});

test('only a refusal about the PIN speaks of admin rights', () => {
  const invalid = (field: string, why: string) => ({ status: 400, code: 'invalid_request', detail: { field, why } });
  assert.match(pairingRefused(invalid('pin', 'is needed'), ''), /admin rights/);
  assert.equal(pairingRefused(invalid('pin', 'is 6 to 12 digits'), '12'), 'The PIN is 6 to 12 digits.');
  assert.equal(pairingRefused(invalid('name', 'is too long'), ''), 'Invalid: name is too long');
});
