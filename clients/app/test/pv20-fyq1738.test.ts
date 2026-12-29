// pv20-fyq1738: an approval says everything its hash covers, so two different
// commands of one class never look the same. No DOM harness: the cards are pinned by source.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { exactly } from '../src/state/present.ts';

const w = { class: 'deploy', target: 'npm', decision: 'ASK' };

test('the command, branch, environment and hash are listed, and nothing empty', () => {
  assert.deepEqual(exactly({ ...w, command: 'npm publish --tag next', branch: 'main', environment: null, diff_hash: '' }), [['Command', 'npm publish --tag next'], ['Branch', 'main']]);
  assert.deepEqual(exactly(w), []);
});

test('paths are said beside a target, and once when they stand in for it', () => {
  assert.deepEqual(exactly({ ...w, paths: ['a', 'b'] }), [['Paths', 'a, b']]);
  assert.deepEqual(exactly({ ...w, target: null, paths: ['a'] }), []);
});

test('both cards show it', () => {
  for (const f of ['Attention', 'Now']) {
    assert.match(readFileSync(new URL(`../src/surfaces/${f}.tsx`, import.meta.url), 'utf8'), /<Exactly of=\{w\} \/>/);
  }
});
