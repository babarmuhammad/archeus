// pv20-fyq192 (Qwen T-2244 findings 4 and 7): two display helpers that take
// server text without reconciling it with what the screen shows.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import * as present from '../src/state/present.ts';

const { resetText } = present;
const selectedClass = (list: string[], cls: string): string =>
  (present as unknown as Record<string, (l: string[], c: string) => string>).selectedClass(list, cls);
const now = Date.parse('2026-10-21T10:00:00Z');

test('resetText says the reset time is unknown when until is not a time', () => {
  assert.equal(resetText('soon', now), 'reset time unknown');
});

test('selectedClass keeps the chosen class while Core still lists it', () => {
  assert.equal(selectedClass(['git_push', 'deploy'], 'deploy'), 'deploy');
});

test('selectedClass falls back to the first listed class when the chosen one is gone', () => {
  assert.equal(selectedClass(['deploy', 'push'], 'git_push'), 'deploy');
});

test('selectedClass is empty when Core lists no class', () => {
  assert.equal(selectedClass([], 'git_push'), '');
});
