// "To review": the queue, the keys and the route. The page itself is checked in
// a browser by tests/v1/e2e/test_spa_fyq1786.py.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { beside, current, move, reviewKey, said, startReview } from '../src/state/review.ts';
import { href, parse } from '../src/nav/destinations.ts';

const item = (id: string, at: string, state = 'CANDIDATE') => ({ id, state, observed_at: at });
const items = [item('c', '2026-03-01'), item('a', '2026-01-01'), item('x', '2025-01-01', 'CONFIRMED'), item('b', '2026-02-01')];

test('the queue holds only candidates, oldest first', () => {
  assert.deepEqual(startReview(items), { order: ['a', 'b', 'c'], pos: 0, skipped: 0 });
});

test('a decision, a skip and a pass each move on; only a skip is counted', () => {
  let q = startReview(items);
  q = move(q, 'a', 'confirmed');
  assert.equal(current(q), 'b');
  q = move(q, 'b', 'skipped');
  assert.equal(current(q), 'c');
  q = move(q, 'c', 'passed');
  assert.equal(current(q), undefined);
  assert.equal(q.skipped, 1);
});

test('a late answer for an item already left moves nothing', () => {
  const q = move(startReview(items), 'a', 'skipped');
  assert.equal(move(q, 'a', 'confirmed'), q);
});

test('what is said names what happened and how many are left', () => {
  assert.equal(said('confirmed', 2), 'Confirmed. 2 left.');
  assert.equal(said('rejected', 0), 'Rejected. 0 left.');
  assert.equal(said('skipped', 1), 'Skipped. 1 left.');
  assert.equal(said('passed', 1, 'A note', 'CONFIRMED'), '“A note” was already decided (confirmed); passed over. 1 left.');
});

test('one key each, and none inside a field, with a modifier or held down', () => {
  const on = (key: string, more: object = {}) => reviewKey({ key, target: null, ...more });
  assert.deepEqual([on('c'), on('r'), on('s'), on('C'), on('x')], ['confirm', 'reject', 'skip', 'confirm', null]);
  for (const more of [{ ctrlKey: true }, { metaKey: true }, { altKey: true }, { repeat: true }]) assert.equal(on('c', more), null);
  const field = { matches: (s: string) => s.includes('input') };
  assert.equal(on('c', { target: field }), null);
  assert.equal(on('r', { target: { isContentEditable: true } }), null);
  assert.equal(on('s', { target: { matches: () => false } }), 'skip');
});

test('beside: what the item would replace, and what it is marked as contradicting', () => {
  const rel = (r: string, src: string, dst: string, extra: object = {}) => ({ rel: r, src_kind: 'knowledge_item', src_id: src, dst_kind: 'knowledge_item', dst_id: dst, ...extra });
  const relations = [rel('supersedes', 'me', 'old'), rel('contradicts', 'me', 'two'), rel('contradicts', 'three', 'me'), rel('relates_to', 'me', 'four'), rel('contradicts', 'me', 'gone', { valid_until: '2026-01-01' })];
  assert.deepEqual(beside({ id: 'me', supersedes_id: 'old', relations }), [
    { id: 'old', how: 'replaces' },
    { id: 'two', how: 'contradicts' },
    { id: 'three', how: 'contradicts' },
  ]);
  assert.deepEqual(beside({ id: 'me', relations: [] }), []);
});

test('the review and its project filter are in the address', () => {
  assert.deepEqual(parse('#/world/review'), { view: 'world', review: true });
  assert.deepEqual(parse('#/world/review/prj_1'), { view: 'world', review: true, project: 'prj_1' });
  assert.equal(href({ view: 'world', review: true }), '#/world/review');
  assert.equal(href({ view: 'world', review: true, project: 'prj_1' }), '#/world/review/prj_1');
});
