// fyq1836 (Q522): Core may ask the PIN for a network folder, so Add folder can be asked for it.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const world = readFileSync(new URL('../src/surfaces/World.tsx', import.meta.url), 'utf8');

test('Add folder asks for the PIN when Core does, and sends it', () => {
  const form = world.slice(world.indexOf('function AddFolder('), world.indexOf('const REMOVE_FOLDER_SAYS'));
  assert.match(form, /\bstepUp\b/);
  assert.match(form, /run=\{\(key, pin\) => api\.addProjectFolder\([^\n]*step_up: pin \}\)\}/);
});
