// fyq1021 (T-2536 F3): a remember card whose read failed must say so, and a detail without a
// state must not throw in render (String(k.data.state) before toLowerCase).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const now = readFileSync(new URL('../src/surfaces/Now.tsx', import.meta.url), 'utf8');
const chatRemember = now.slice(now.indexOf('function ChatRemember'), now.indexOf('/** A widening or standing directive'));

test('a failed knowledge read shows the error on the remember card', () => {
  assert.match(chatRemember, /k\.error/);
});

test('the state text in the remember card cannot throw when the state is missing', () => {
  assert.match(chatRemember, /String\(k\.data\.state \?\? 'unknown'\)\.toLowerCase\(\)/);
  assert.doesNotMatch(chatRemember, /k\.data\.state\.toLowerCase/);
});
