// T-2567 triage (fyq1117, item 9): the read answers on screen keep the last 50 and reset with the conversation.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { keepAnswers } from '../src/data/slash.ts';

test('a 60-answer sequence keeps the last 50 answers', () => {
  let list: { command: string; rows: [string, string][] }[] = [];
  for (let i = 0; i < 60; i++) list = keepAnswers(list, { command: `c${i}`, rows: [] });
  assert.equal(list.length, 50);
  assert.equal(list[0].command, 'c10');
  assert.equal(list[49].command, 'c59');
});

test('Conversation adds read answers through the cap and empties them when the conversation changes', () => {
  const src = readFileSync(new URL('../src/surfaces/Now.tsx', import.meta.url), 'utf8');
  assert.match(src, /setAnswers\(\(cur\) => keepAnswers\(cur, \{ command: read\.command/);
  assert.match(src, /useEffect\(\(\) => setAnswers\(\[\]\), \[conversation\]\);/);
});
