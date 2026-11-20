// withHeadingIds: every <h2> anchor is unique, an authored id is never renamed by a
// slug, and a section-N fallback does not move when an unrelated heading changes.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { withHeadingIds } from '../components/blog/prose.ts';

const idsOf = (html: string) => [...html.matchAll(/<h2[^>]* id="([^"]+)"/g)].map((m) => m[1]);
const TODO = 'fyq207 probe: removed in the fix commit';

test('two authored duplicate ids get distinct anchors', { todo: TODO }, () => {
  const { html, headings } = withHeadingIds('<h2 id="x">A</h2><h2 id="x">B</h2>');
  const ids = idsOf(html);
  assert.equal(new Set(ids).size, ids.length, `duplicate anchors: ${ids.join(', ')}`);
  assert.deepEqual(headings.map((h) => h.id), ids);
  assert.equal(ids[0], 'x', 'the first heading keeps its authored id');
});

test('an authored id is kept when an earlier heading slugs to the same text', { todo: TODO }, () => {
  const { html } = withHeadingIds('<h2>Foo</h2><h2 id="foo">Bar</h2>');
  assert.match(html, /<h2 id="foo">Bar<\/h2>/);
  const ids = idsOf(html);
  assert.equal(new Set(ids).size, ids.length, `duplicate anchors: ${ids.join(', ')}`);
});

test('a section-N fallback id does not move when an authored-id heading comes before it', { todo: TODO }, () => {
  const alone = withHeadingIds('<h2>日本語</h2>').headings[0].id;
  const after = withHeadingIds('<h2 id="intro">Intro</h2><h2>日本語</h2>').headings[1].id;
  assert.equal(after, alone);
});
