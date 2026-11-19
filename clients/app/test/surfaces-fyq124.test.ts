// pv20-fyq124: two surface states outlive the item or input they were read for.
// Forget keeps its dry-run preview across items (no key on the component), so
// the preview of one item is offered as the basis for forgetting another; and
// Simulate keeps a verdict for a class or target the user has since changed.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const world = readFileSync(new URL('../src/surfaces/World.tsx', import.meta.url), 'utf8');
const control = readFileSync(new URL('../src/surfaces/Control.tsx', import.meta.url), 'utf8');
const simulate = control.slice(control.indexOf('function Simulate()'), control.indexOf('\n}', control.indexOf('function Simulate()')));

test('Forget is keyed by its item, so a preview never carries to another item', { todo: 'World.tsx:286 renders <Forget id={k.id} /> with no key: the preview of one item is reused for the next' }, () => {
  assert.match(world, /<Forget key=\{k\.id\} id=\{k\.id\} \/>/);
});

test('Simulate drops its verdict when the action class or target is edited', { todo: 'Control.tsx Simulate keeps the last verdict after the class or target changes' }, () => {
  assert.match(simulate, /setCls\(e\.target\.value\);\s*setGot\(null\);/);
  assert.match(simulate, /setTarget\(e\.target\.value\);\s*setGot\(null\);/);
});
