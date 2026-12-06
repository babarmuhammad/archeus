import { test } from 'node:test';
import assert from 'node:assert/strict';
import { estopSaid, presenceLabel } from '../src/state/present.ts';

test('an accepted stop that does not list what it stopped alerts instead of claiming zero', () => {
  const s = estopSaid('estop', { ok: true, out: { armed: false } } as never);
  assert.equal(s.text, 'Emergency stop: Core did not report what it stopped; Core is disarmed until re-armed.');
  assert.equal(s.alert, true);
  assert.equal(s.when, false);
});

test('a presence state the client does not know is said as unknown, not left blank', () => {
  assert.equal(presenceLabel({ state: 'mystery' as never, connections: 0 }), 'presence unknown');
});
