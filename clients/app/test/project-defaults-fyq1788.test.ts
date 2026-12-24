// New session opens with the project's defaults picked; a choice in the form wins.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { chosen } from '../src/state/newsession.ts';

const now = { harness_id: 'fake_b', account_id: 'acc_1', model: 'big', effort: 'high' };

test('the project’s defaults are preselected', () => {
  assert.deepEqual(chosen({}, now, 'fake_a'), { harness: 'fake_b', account: 'acc_1', model: 'big', effort: 'high', mode: '', folder: '' });
  assert.deepEqual(chosen({}, {}, 'fake_a'), { harness: 'fake_a', account: '', model: '', effort: '', mode: '', folder: '' });
});

test('what the person picked wins, the empty choice too', () => {
  assert.equal(chosen({ account: '' }, now, 'fake_a').account, '');
  assert.equal(chosen({ effort: 'low' }, now, 'fake_a').effort, 'low');
});

test('another tool takes none of the default tool’s choices', () => {
  assert.deepEqual(chosen({ harness: 'fake_a' }, now, 'fake_a'), { harness: 'fake_a', account: '', model: '', effort: '', mode: '', folder: '' });
});
