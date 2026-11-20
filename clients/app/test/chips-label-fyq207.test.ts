// chipText prints a label only when it is a string: Core's schema says label is a
// string, and a row that breaks it must not print "[object Object]" or a stray number.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { chipText, type Current } from '../src/state/chips.ts';

const act = (over: Record<string, unknown>) =>
  ({ action_class: 'read', label: 'a.py', decision: 'allow', seq: 1, ...over }) as unknown as Current;

test('chipText keeps the verb and drops a label that is not a string', { todo: 'fyq207 probe: non-string label is printed' }, () => {
  assert.equal(chipText(act({ label: 42 })), 'reading');
  assert.equal(chipText(act({ label: { x: 1 } })), 'reading');
  assert.equal(chipText(act({ label: ['a'] })), 'reading');
});

test('chipText still prints a string label', () => {
  assert.equal(chipText(act({ label: 'a.py' })), 'reading a.py');
});
