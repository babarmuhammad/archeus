// fyq722 (T-9406 F8, F10): a server kind is looked up in MACHINE by own key only,
// and the step-up PIN is masked and cleared after the approval decision.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const read = (p: string) => readFileSync(new URL(`../src/${p}`, import.meta.url), 'utf8');

test('MACHINE is read by own key at every surface that indexes it by kind', () => {
  assert.doesNotMatch(read('surfaces/Attention.tsx'), /MACHINE\[/);
  assert.doesNotMatch(read('surfaces/Control.tsx'), /MACHINE\[/);
  assert.doesNotMatch(read('surfaces/Now.tsx'), /MACHINE\[/);
  assert.match(read('surfaces/Attention.tsx'), /own\(MACHINE, item\.kind\)/);
  assert.match(read('surfaces/Control.tsx'), /own\(MACHINE, i\.kind\)/);
  assert.match(read('surfaces/Now.tsx'), /own\(MACHINE, i\.kind\)/);
});

test('the approval PIN input is masked', () => {
  const src = read('surfaces/Attention.tsx');
  assert.match(src, /<input type="password" inputMode="numeric"/);
});

test('the approval PIN is cleared once the decision is reported', () => {
  const src = read('surfaces/Attention.tsx');
  assert.match(src, /report=\{\(\w*\) => \{?\s*setPin\(''\)/);
});
