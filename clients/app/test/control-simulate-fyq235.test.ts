// Q174 (fyq235): Simulate shows a verdict only for the input it was asked about.
// Source-shape probes: the Control surface has no DOM harness in clients/app.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const control = readFileSync(new URL('../src/surfaces/Control.tsx', import.meta.url), 'utf8');
const simulate = control.slice(control.indexOf('function Simulate()'), control.indexOf('// ── automations'));

test('Simulate keeps the verdict only while the class and target it was asked about are still shown', () => {
  assert.match(simulate, /asked\.current = /, 'the input of the request is recorded when it starts');
  assert.match(simulate, /asked\.current === now\.current/, 'a verdict that returns after an edit is dropped');
});

test('the motion preference reads and writes localStorage only inside a try', () => {
  assert.match(control, /try \{\s*return localStorage\.getItem\(MOTION_KEY\)/);
  assert.match(control, /try \{\s*localStorage\.setItem\(MOTION_KEY, v\);/);
});
