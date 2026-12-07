// fyq1030 (T-2541 F10): ChatAsk must send `pause` for a pause card and `resume` only for a
// resume card. A pin on the branch order, so a future split ternary cannot turn pause into resume.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const now = readFileSync(new URL('../src/surfaces/Now.tsx', import.meta.url), 'utf8');
const start = now.indexOf('function ChatAsk');
const chatAsk = now.slice(start, now.indexOf('\n}\n', start));

test('the pause branch of ChatAsk sends pause, not resume', () => {
  assert.match(chatAsk, /type === 'pause'[\s\S]*?text: 'pause'/);
  assert.doesNotMatch(chatAsk, /type === 'pause'[^?]*\?[^:]*text: 'resume'/);
});

test('only the final branch of ChatAsk sends resume', () => {
  assert.match(chatAsk, /text: 'pause'[\s\S]*?text: 'resume'/);
});
