"""Gap pins for tools/mkdocs_hooks.py section splitting and the FAQ and HowTo
builders. Loaded by path with a fake page; mkdocs is not imported.
"""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location('mkhooks', ROOT / 'tools' / 'mkdocs_hooks.py')
mh = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mh)


class _FakePage:
    def __init__(self, title='T', meta=None, canonical_url='https://h/p'):
        self.title = title
        self.meta = meta or {}
        self.canonical_url = canonical_url


def test_sections_order_and_quote_strip():
    md = '## "claude.exe not found"\n\nbody\n\n## Second\n\nmore'
    assert mh._sections(md) == [('claude.exe not found', 'body'), ('Second', 'more')]


def test_empty_section_dropped():
    assert mh._sections('## A\n\n## B\n\ntext') == [('B', 'text')]


def test_front_matter_not_a_section():
    assert mh._sections('---\ntitle: x\n---\n## A\n\nbody') == [('A', 'body')]


def test_triple_hash_is_not_a_section():
    assert mh._sections('## A\n\n### sub\n\nx') == [('A', '### sub x')]


def test_faq_shape_and_none_when_empty():
    page = _FakePage()
    assert mh._faq('no headings here', page) is None
    faq = mh._faq('## A\n\nbody\n\n## B\n\nmore', page)
    assert faq == {
        '@context': 'https://schema.org',
        '@type': 'FAQPage',
        '@id': 'https://h/p#faq',
        'name': 'T',
        'mainEntity': [
            {'@type': 'Question', 'name': 'A',
             'acceptedAnswer': {'@type': 'Answer', 'text': 'body'}},
            {'@type': 'Question', 'name': 'B',
             'acceptedAnswer': {'@type': 'Answer', 'text': 'more'}},
        ],
    }


def test_howto_needs_two_numbered_steps():
    page = _FakePage()
    assert mh._howto('## 1. A\n\nx', page, None) is None
    assert mh._howto('## Topic\n\nx\n\n## Other\n\ny', page, None) is None
    steps = mh._howto('## 1) A\n\nx\n\n## 2) B\n\ny', page, None)['step']
    assert [(s['position'], s['name']) for s in steps] == [(1, 'A'), (2, 'B')]


@pytest.mark.skip(reason='PREMISE latent: HowTo step anchor (tools/mkdocs_hooks.py:137-138) is '
                         're.sub slug, not markdown toc slugify; "1. Install claude.exe" gives '
                         '1-install-claude-exe vs 1-install-claudeexe. No such heading at tip.')
def test_step_anchor_matches_toc_slug():
    step = mh._howto('## 1. Install claude.exe\n\na\n\n## 2. x\n\nb', _FakePage(), None)['step'][0]
    assert step['url'] == 'https://h/p#1-install-claudeexe'


def test_step_url_and_position():
    step = mh._howto('## 1. Install\n\na\n\n## 2. Launch\n\nb', _FakePage(), None)['step'][1]
    assert step == {'@type': 'HowToStep', 'position': 2, 'name': 'Launch', 'text': 'b',
                    'url': 'https://h/p#2-launch'}


def test_flags_select_the_shape():
    md = '## 1. A\n\nx\n\n## 2. B\n\ny'
    assert mh._derived_jsonld(md, _FakePage(), None) is None
    faq = mh._derived_jsonld(md, _FakePage(meta={'faq_from_headings': True}), None)
    assert faq['@type'] == 'FAQPage'
    howto = mh._derived_jsonld(md, _FakePage(meta={'howto_from_headings': True}), None)
    assert howto['@type'] == 'HowTo'


@pytest.mark.skip(reason='PREMISE latent: _sections (tools/mkdocs_hooks.py:105) splits a "## " line '
                         'inside a fence as a heading. Docstring says "every ##"; no ## inside a '
                         'fence at tip.')
def test_fenced_hash_line_is_not_a_heading():
    names = [name for name, _ in mh._sections('## A\n\n```\n## shell comment\necho ok\n```\n')]
    assert 'shell comment' not in names
