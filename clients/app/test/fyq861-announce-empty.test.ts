// pv20-fyq861 (T-9364 #7): an empty offer used to spend the 5 s slot and overwrite the
// pending text, so a real message waiting for its turn was lost. An empty offer must
// leave the limiter untouched.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { limiter } from '../src/a11y/announce.ts';

test('an empty offer does not discard the pending announcement or spend the slot', () => {
  const l = limiter(5000);
  assert.equal(l.offer('first', 0), 'first');
  assert.equal(l.offer('second', 1000), null);
  assert.equal(l.offer('', 2000), null);
  assert.equal(l.flush(5000), 'second');
});
