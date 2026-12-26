// fyq855: a failed Forget preview that is not a Core error must not be labelled a network failure.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const world = readFileSync(new URL('../src/surfaces/World.tsx', import.meta.url), 'utf8');

test('Forget labels a non-Core dry-run failure without calling it network', () => {
  assert.doesNotMatch(world, /new CoreError\(0, 'network'/);
  assert.match(world, /catch \(e\) \{\s*setErr\(e instanceof CoreError \? explain\(e\) : /);
});
