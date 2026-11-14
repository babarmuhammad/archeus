"""Text probes for www/lib/blog.ts (parse, allPosts, getPost).

The www package has no test runner and its node_modules are not installed, so
blog.ts is never executed here: these checks read the source as text, the way
tests/test_site_legal.py does. They pin the shape of the code, not its output.
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
BLOG = ROOT / 'www' / 'lib' / 'blog.ts'

STRIP = r'^#[^\n]*\r?\n'


@pytest.fixture(scope='module')
def src():
    return BLOG.read_text(encoding='utf-8')


def test_dir_is_content_blog(src):
    assert "path.join(process.cwd(), 'content', 'blog')" in src


def test_post_type_fields(src):
    body = re.search(r'export type Post = \{(.*?)\n\};', src, re.S).group(1)
    for field in ('slug', 'title', 'description', 'date', 'updated', 'tags', 'author', 'faq', 'html', 'text'):
        assert re.search(rf'^\s*{field}\??:', body, re.M), field


def test_iso_date_shapes(src):
    assert 'v instanceof Date' in src
    assert 'v.toISOString().slice(0, 10)' in src
    assert "String(v ?? '').slice(0, 10)" in src


def test_slug_title_updated_fallbacks(src):
    assert "slug: file.replace(/\\.md$/, '')" in src
    assert 'title: String(data.title ?? file)' in src
    assert 'updated: isoDate(data.updated ?? data.date)' in src


def test_tags_and_faq_normalised(src):
    assert 'tags: Array.isArray(data.tags) ? data.tags.map(String) : []' in src
    assert 'Array.isArray(data.faq)' in src
    assert "q: String(f?.q ?? '')" in src
    assert "a: String(f?.a ?? '')" in src


def test_all_posts_missing_dir_and_order(src):
    assert re.search(r'catch \{\s*return \[\];\s*\}', src)
    assert 'b.date.localeCompare(a.date)' in src


def test_get_post_by_slug(src):
    assert 'p.slug === slug' in src


def test_get_post_rebuilds_every_post(src):
    assert 'allPosts().find' in src


def test_premise_first_hash_line_stripped_pattern(src):
    assert "content.replace(/^#[^\\n]*\\r?\\n/, '')" in src


@pytest.mark.xfail(
    strict=True,
    reason=(
        "www/lib/blog.ts:37 strips the first body line whenever it starts with '#', "
        "so the H2 'The short' that opens all seven posts is dropped from html; the "
        "comment at 33-36 says the pattern targets an H1"
    ),
)
def test_defect_first_h2_survives_the_strip():
    assert re.match(STRIP, '## The short\r\n\r\nBody text.\r\n') is None
