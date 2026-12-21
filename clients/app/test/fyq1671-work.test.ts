// T-9750 #6 and T-9790 #3: a mission in a state with no class (present() returns 'neutral') fell
// into the Failed or cancelled group, and the comment over groupOf claimed more than its guard does.
// Work.tsx cannot be imported under node's type stripping, so these are source-shape pins.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const work = readFileSync(new URL('../src/surfaces/Work.tsx', import.meta.url), 'utf8');

test('a mission in an unknown state has a group of its own', () => {
  assert.match(work, /\{ id: 'other', title: '[^']+', classes: \['neutral'\] \}/);
  assert.match(work, /\{ id: 'ended', title: 'Failed or cancelled', classes: \['failed', 'inactive'\] \}/);
});

test('the Needs you comment states the terminal states it leaves out', () => {
  assert.equal(work.includes('whatever its state says'), false);
});
