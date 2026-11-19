import { test } from 'node:test';
import assert from 'node:assert/strict';
import { humanDate, withHeadingIds } from '../components/blog/prose.ts';

test('humanDate refuses a calendar date that does not exist', () => {
  assert.throws(() => humanDate('2026-02-30'));
  assert.throws(() => humanDate('2026-02-29'));
});

test('withHeadingIds anchors a heading whose text has no ASCII letters', () => {
  const { headings } = withHeadingIds('<h2>日本語</h2>');
  assert.equal(headings.length, 1);
});

test('withHeadingIds keeps the letters of an accented heading in its slug', () => {
  const { headings } = withHeadingIds('<h2>Über</h2>');
  assert.deepEqual(headings.map((h) => h.id), ['uber']);
});
