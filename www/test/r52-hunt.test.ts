import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { humanDate, withHeadingIds } from '../components/blog/prose.ts';

/* lib/blog.ts imports gray-matter, which is not installed here, so it cannot be
   loaded. These read its source instead, as tests/test_gaps18_www_blog.py does. */
const blogSource = readFileSync(new URL('../lib/blog.ts', import.meta.url), 'utf8');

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

test('a post with no title is titled from its slug, not its file name', { todo: 'blog.ts parse(): String(data.title ?? file) makes a title-less post read "name.md" in its h1, RSS title and og:title' }, () => {
  assert.doesNotMatch(blogSource, /String\(data\.title \?\? file\)/);
});

test('a front-matter tags scalar is kept as one tag, not dropped', { todo: 'blog.ts parse(): tags: claude-code (a string, not a list) is dropped to [] by Array.isArray with no error' }, () => {
  assert.doesNotMatch(blogSource, /Array\.isArray\(data\.tags\) \? data\.tags\.map\(String\) : \[\]/);
});

test('a heading with no text gets no TOC entry', { todo: 'withHeadingIds: the section-N fallback also fires for an empty heading, so <h2></h2> and an image-only heading get a blank TOC label' }, () => {
  assert.deepEqual(withHeadingIds('<h2></h2>').headings, []);
  assert.deepEqual(withHeadingIds('<h2><img src="x" alt="y"></h2>').headings, []);
});

const rssSource = readFileSync(new URL('../app/blog/rss.xml/route.ts', import.meta.url), 'utf8');

test('the RSS item link and guid are XML-escaped', { todo: 'app/blog/rss.xml/route.ts interpolates the URL into <link> and <guid> without esc(), so a post file named R&D.md emits a raw & the feed parser rejects' }, () => {
  assert.doesNotMatch(rssSource, /<link>\$\{link\}<\/link>/);
  assert.doesNotMatch(rssSource, /isPermaLink="true">\$\{link\}</);
});
