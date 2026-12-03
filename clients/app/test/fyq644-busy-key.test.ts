// fyq644: a `503 busy` can follow admission (server.py run(): fut.result times out
// after the command was queued, and the command may still commit; p3.5b §5.2). So
// after the retry is also busy the outcome is unknown, like a network cut: the
// ActionButton keeps the key, so the user's next press cannot commit a second copy.
// A genuine refusal (any other code) still rotates it.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { keyAfter } from '../src/data/commands.ts';

const ui = readFileSync(new URL('../src/components/ui.tsx', import.meta.url), 'utf8');

test('fyq644: a busy answer after its retry keeps the key (outcome unknown, command may commit)', () => {
  assert.match(ui, /unknown = ce\.code === 'network' \|\| ce\.code === 'busy'/);
  assert.match(ui, /keys\.current\.set\(sig, keyAfter\(k, unknown \? 'network' : outcome\)\)/);
});

test('fyq644: a genuine refusal still rotates the key', () => {
  assert.equal(keyAfter('k1', 'refused', () => 'NEW'), 'NEW');
  assert.match(ui, /outcome = ce\.code === 'network' \? 'network' : 'refused'/);
});
