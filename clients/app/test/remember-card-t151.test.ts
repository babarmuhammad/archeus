// A remember card confirms its candidate with one call to the existing knowledge
// confirm route (T-151 G4), and only while the item is still a CANDIDATE.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const now = readFileSync(new URL('../src/surfaces/Now.tsx', import.meta.url), 'utf8');
const chatRemember = now.slice(now.indexOf('function ChatRemember'), now.indexOf('/** A widening or standing directive'));

test('Confirm calls the existing confirmKnowledge helper with only the idempotency key', () => {
  assert.match(chatRemember, /api\.confirmKnowledge\(send\(\), id, \{ idempotency_key: key \}\)/);
});

test('the Confirm button is shown only while the item is a CANDIDATE', () => {
  assert.match(chatRemember, /const candidate = k\.data\?\.state === 'CANDIDATE';/);
  assert.match(chatRemember, /\{candidate \? \(\s*<div className="row">\s*<ActionButton label="Confirm"/);
});

test('the remember card is routed only when it carries a scope, so other knowledge cards are unchanged', () => {
  assert.match(now, /type === 'knowledge' && kind === 'knowledge_item' && typeof \(card as \{ scope\?: unknown \}\)\.scope === 'string'\) return <ChatRemember/);
});
