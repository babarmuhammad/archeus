import { test } from 'node:test';
import assert from 'node:assert/strict';
import { humanDate, withHeadingIds } from '../components/blog/prose.ts';

const idsOf = (html: string) => [...html.matchAll(/<h2[^>]* id="([^"]+)"/g)].map((m) => m[1]);

test('withHeadingIds gives every heading its own anchor', () => {
  const { html, headings } = withHeadingIds('<h2>Foo</h2><h2>Foo</h2><h2>Foo 2</h2>');
  const ids = idsOf(html);
  assert.equal(new Set(ids).size, ids.length, `duplicate anchors: ${ids.join(', ')}`);
  assert.deepEqual(headings.map((h) => h.id), ids);
});

test('humanDate refuses a front-matter date that is not yyyy-mm-dd', () => {
  assert.throws(() => humanDate('2026-9-1'));
});
