// Q380 (owner): only an upper-case Z or a ±HH:MM offset makes a stamp carry a zone; a naive
// stamp was read as browser-local time (T-9708 #2).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { ago, resetText } from '../src/state/present.ts';

const now = Date.parse('2026-12-21T10:00:00Z');

test('a stamp without a zone designator is shown as unknown, not read as local time', () => {
  assert.equal(ago('2026-12-21T09:00:00', now), '—');
  assert.equal(resetText('2026-12-21T09:00:00', now), 'reset time unknown');
  assert.equal(ago('2026-12-21T09:00:00z', now), '—', 'a lower-case z is not the zone');
});

test('a stamp with Z or a numeric offset keeps its instant', () => {
  assert.equal(ago('2026-12-21T09:00:00Z', now), '1 h ago');
  assert.equal(ago('2026-12-21T08:00:00+02:00', now), '4 h ago');
});

