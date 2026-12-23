// pv20-fyq1698: a request made because a task changed what decides its checks
// shows Core's reason and file list, not "Nothing deterministic could check this".
// The component is pinned by source shape: clients/app has no DOM harness.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { humanAsk } from '../src/state/present.ts';

const OLD = /Nothing deterministic could check this/;
const names = Array.from({ length: 20 }, (_, i) => `tests/check_${i}_${'x'.repeat(90)}.py (changed)`).join(', ');
const changed = `This task changed files that decide whether its checks pass; confirm the change is intended: ${names}, and 1 more`;
const unread = 'Whether this task changed files that decide its checks pass could not be read (git could not list the change); confirm the change is intended';
const judging = { index: null, text: changed, check: 'human', result: 'unknown' };
const mine = { index: 0, text: 'you like it', check: 'human', result: 'unknown' };

test('a judging-files request says the reason and every file, not the fixed sentence', () => {
  for (const reason of [changed, unread]) {
    const ask = humanAsk(reason, [{ ...judging, text: reason }]);
    assert.equal(ask.why, reason);
    assert.deepEqual(ask.open, []);
    assert.doesNotMatch(ask.why, OLD);
  }
});

test('an ordinary criterion asked in the same request is shown with the files', () => {
  const ask = humanAsk(changed, [mine, judging]);
  assert.equal(ask.why, changed);
  assert.deepEqual(ask.open, ['you like it']);
  assert.match(ask.lead, /also/);
});

test('an ordinary human criterion keeps the old sentence and says what to judge', () => {
  const passed = { index: 1, text: 'tests pass', check: 'command', result: 'passed' };
  const ask = humanAsk(null, [mine, passed]);
  assert.match(ask.why, OLD);
  assert.deepEqual(ask.open, ['you like it']);
  assert.doesNotMatch(ask.lead, /also/);
  assert.deepEqual(humanAsk(null, null).open, []);
});

test('the verification card renders that answer as plain, wrapping text', () => {
  const src = readFileSync(new URL('../src/surfaces/Attention.tsx', import.meta.url), 'utf8');
  const card = src.slice(src.indexOf('function VerificationDecision('), src.indexOf('function KnowledgeProposal('));
  assert.match(card, /humanAsk\(item\.reason, fresh\.data\?\.criteria\)/);
  assert.match(card, /<p className="att-why">[\s\S]*?ask\.why/);
  assert.match(card, /ask\.open\.map\(/);
  assert.doesNotMatch(card, OLD);
  const css = readFileSync(new URL('../src/styles/app.css', import.meta.url), 'utf8');
  assert.match(css, /\.att-why \{[^}]*overflow-wrap: anywhere;/);
});
