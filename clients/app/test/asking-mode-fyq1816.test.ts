// A refusal that offers asking modes (owner Q502): the app takes them from Core's answer.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { offeredModes } from '../src/state/newsession.ts';
import { CoreError } from '../src/api/transport.ts';

test('the offered modes are the ones Core’s refusal names', () => {
  assert.deepEqual(offeredModes(new CoreError(403, 'not_permitted', { why: 'x', pick: ['default', 'plan'] })), ['default', 'plan']);
});

test('any other failure offers nothing', () => {
  assert.deepEqual(offeredModes(new CoreError(403, 'not_permitted', { why: 'x' })), []);
  assert.deepEqual(offeredModes(new CoreError(0, 'network', {})), []);
  assert.deepEqual(offeredModes(new Error('x')), []);
});
