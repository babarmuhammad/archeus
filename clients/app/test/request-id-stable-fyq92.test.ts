// pv20-fyq92: Resume and Hand off sent a fresh request_id on every press. A retry
// after a dropped response reuses the action's idempotency key, but its body
// carries another request_id, so the writer refuses it as "already used for a
// different request" instead of answering the stored result. The request_id
// must be the action's key, so a retry sends the same body.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const control = readFileSync(new URL('../src/surfaces/Control.tsx', import.meta.url), 'utf8');

test('a session command takes its request_id from the action key, not a fresh id per press', () => {
  assert.doesNotMatch(control, /rid\(\)/);
  assert.match(control, /api\.resumeSession\(send\(\), x\.id, \{ request_id: key,/);
  assert.match(control, /api\.handoffSession\(send\(\), x\.id, \{ request_id: key,/);
});
