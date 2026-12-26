// T-2563 #5 and #7 (card fyq1068): the slash menu matches names case-insensitively,
// and the Send key carries the command tag in its identity so a retry never mixes them.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { commandBody, sendSig, slashRows } from '../src/data/slash.ts';
import type { Command } from '../src/api/generated.ts';

const row = (over: Partial<Command> & { name: string }): Command => ({
  aliases: [],
  class: 'PROPOSE',
  args: '',
  description: { en: 'd', it: '' },
  available: true,
  reason: '',
  ...over,
});

test('a catalogue row with a capital in its name is reachable from the menu', () => {
  const rows = slashRows([row({ name: 'Bug', aliases: ['Fix'] })], 'bu');
  assert.equal(rows.length, 1, 'the typed prefix is lower-cased, so the row must match its folded name');
  assert.equal(slashRows([row({ name: 'Bug', aliases: ['Fix'] })], 'fi').length, 1, 'aliases fold too');
});

test('the send key differs between a tagged and an untagged send of the same text', () => {
  const picked = { name: 'mission', text: '/mission ' };
  assert.notEqual(sendSig(picked, '/mission '), sendSig(null, '/mission '));
  assert.equal(sendSig(null, 'hello'), 'hello', 'an untagged send keeps the plain text as its key');
});

test('the send key drops the tag once the text is edited away from the pick', () => {
  const picked = { name: 'mission', text: '/mission ' };
  assert.equal(sendSig(picked, '/mission x'), '/mission x');
});

test('the composer keys Send by the tag-aware signature', () => {
  const now = readFileSync(new URL('../src/surfaces/Now.tsx', import.meta.url), 'utf8');
  assert.match(now, /sig=\{sendSig\(picked, text\)\}/);
});

// OWNER (fyq1068, T-2563 #6): command_id is fed the send's idempotency key. Core has no reader for
// it (triage-fyq1046), and slash-menu-fyq910.test.ts pins commandBody's output, so the change is
// the owner's call. Recommendation: send the picked row's id, or drop the field.
test('the command tag carries the picked row, not the send key', { todo: 'OWNER: command_id is the send key' }, () => {
  const picked = { name: 'mission', text: '/mission ' };
  assert.deepEqual(commandBody(picked, '/mission ', 'k1'), { command: { name: 'mission' } });
});
