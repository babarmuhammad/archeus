import { test } from 'node:test';
import assert from 'node:assert/strict';
import { humanDate, withHeadingIds } from '../components/blog/prose.ts';

test('humanDate refuses a calendar date that does not exist', { todo: 'humanDate only checks for NaN, and V8 rolls 2026-02-30 over to 2 March, so a mistyped front-matter date renders as a real date' }, () => {
  assert.throws(() => humanDate('2026-02-30'));
  assert.throws(() => humanDate('2026-02-29'));
});

test('withHeadingIds anchors a heading whose text has no ASCII letters', { todo: 'slugify leaves an empty id for a heading with no ASCII letters, so the heading gets no anchor and is missing from the TOC' }, () => {
  const { headings } = withHeadingIds('<h2>日本語</h2>');
  assert.equal(headings.length, 1);
});

test('withHeadingIds keeps the letters of an accented heading in its slug', { todo: 'slugify deletes non-ASCII letters instead of folding them: the heading Über gets the anchor ber' }, () => {
  const { headings } = withHeadingIds('<h2>Über</h2>');
  assert.deepEqual(headings.map((h) => h.id), ['uber']);
});
