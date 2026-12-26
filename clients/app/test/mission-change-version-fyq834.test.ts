// T-2388 #2: a mission change never sends a null expected_version. Core skips its
// version check on null, so the save must be disabled while the version is unknown.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const now = readFileSync(new URL('../src/surfaces/Now.tsx', import.meta.url), 'utf8');

test('the mission save never sends a null expected_version', () => {
  const line = now.split('\n').find((l) => l.includes('setMissionResources(send()'));
  assert.ok(line, 'the mission save is in Now.tsx');
  assert.doesNotMatch(line, /expected_version: m\.data\?\.version \?\? null/);
  assert.match(line, /disabled=\{typeof m\.data\?\.version === 'number' \? null :/);
});
