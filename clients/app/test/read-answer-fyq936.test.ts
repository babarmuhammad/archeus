// P28 S10b: a READ slash command's answer (ReadAnswer) shows in the chat as a reply
// from Archeus; a MessagePosted answer behaves as before.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { readAnswerOf, readRows } from '../src/data/slash.ts';

const now = readFileSync(new URL('../src/surfaces/Now.tsx', import.meta.url), 'utf8');

test('a read answer is recognised and keeps its command', () => {
  const a = readAnswerOf({ kind: 'read', command: 'status', result: { state: 'ok' } });
  assert.ok(a);
  assert.equal(a.command, 'status');
});

test('a MessagePosted answer is not a read answer', () => {
  assert.equal(readAnswerOf({ message_id: 'm1', conversation_id: 'primary', seq: 3 }), null);
  assert.equal(readAnswerOf(undefined), null);
  assert.equal(readAnswerOf(null), null);
});

test('a read answer renders its result as label and value rows', () => {
  const rows = readRows({ state: 'ok', armed: true, missions: { count: 2 }, tags: ['a', 'b'], gone: null });
  assert.deepEqual(rows, [
    ['state', 'ok'],
    ['armed', 'true'],
    ['missions · count', '2'],
    ['tags', 'a, b'],
    ['gone', 'none'],
  ]);
});

test('a list of objects is rows numbered by position', () => {
  assert.deepEqual(readRows({ projects: [{ name: 'x' }, { name: 'y' }] }), [
    ['projects 1 · name', 'x'],
    ['projects 2 · name', 'y'],
  ]);
});

test('an empty result is no rows, not an error', () => {
  assert.deepEqual(readRows({}), []);
});

test('nested depth is capped so a deep result cannot recurse without end', () => {
  const deep: Record<string, unknown> = { a: { b: { c: { d: { e: { f: 'deep' } } } } } };
  const rows = readRows(deep);
  assert.equal(rows.length, 1);
  assert.match(rows[0][0], /^a/);
  assert.equal(typeof rows[0][1], 'string');
});

test('the thread shows a read answer from Archeus and says once it is not saved', () => {
  assert.match(now, /readAnswerOf\(out\)/);
  assert.match(now, /not saved/);
});

test('a MessagePosted send still sets the sent line as before', () => {
  assert.match(now, /const read = readAnswerOf\(out\)/);
  assert.match(now, /\belse setSent\(text\);/);
});
