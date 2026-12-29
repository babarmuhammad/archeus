// Screens speak a person's words: no internal gate or card ids in what is shown.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { inventoryLines } from '../src/state/present.ts';

test('no internal id on the mission screen or in the inherited settings', () => {
  const tsx = readFileSync(new URL('../src/surfaces/Mission.tsx', import.meta.url), 'utf-8');
  const shown = tsx.split('\n').filter((l) => !/^\s*(\/\/|\/\*|\*|\{\/\*)/.test(l));
  assert.deepEqual(shown.filter((l) => /\(P\d+\)/.test(l)), []);
  const lines = inventoryLines({ observed: false, items: [] } as never);
  assert.deepEqual(lines.filter(([, v]) => /PV-\d+/.test(v)), []);
});
