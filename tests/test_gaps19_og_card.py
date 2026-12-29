"""Greedy wrap and tagline/bullet layout in tools/make_og_card.py.

_wrap is driven by a stub drawer whose textlength is len(text), so no font is
needed. The layout checks are arithmetic on the constants read from the source.
draw_card is never called: nothing here writes under docs/ or www/public.
"""

import importlib.util
import os
from pathlib import Path

import pytest

pytest.importorskip('PIL', reason='the card generator needs Pillow')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_PATH = os.path.join(ROOT, 'tools', 'make_og_card.py')


def _load():
    spec = importlib.util.spec_from_file_location('make_og_card', SRC_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


mod = _load()


class _Stub:
    def textlength(self, text, font=None):
        return len(text)


def _wrap(text, maxw):
    return mod._wrap(_Stub(), text, None, maxw)


def test_greedy_wrap_breaks_before_overflow():
    assert _wrap('aaa bbb ccc', 7) == ['aaa bbb', 'ccc']


def test_empty_text_gives_no_lines():
    assert _wrap('', 10) == []
    assert _wrap('   ', 10) == []


def test_overlong_word_is_not_split():
    assert _wrap('abcdefghij', 4) == ['abcdefghij']


def test_last_line_flushed():
    assert _wrap('a b', 100) == ['a b']


def test_tag_is_one_string_and_width_pinned():
    assert mod.TAG_W == 600
    assert '\n' not in mod.TAG
    assert mod.TAG == 'The memory and workspace layer for AI coding agents.'


def test_layout_constants_pinned():
    src = Path(SRC_PATH).read_text(encoding='utf-8')
    for literal in ('y = 196', 'y += 48', 'y = 336', 'y += 42'):
        assert src.count(literal) == 1, literal


def test_fourth_tagline_line_would_overlap_bullets():
    src = Path(SRC_PATH).read_text(encoding='utf-8')
    tag_y, tag_step, bullet_y = 196, 48, 336
    assert 'y = %d' % tag_y in src and 'y += %d' % tag_step in src
    assert 'y = %d' % bullet_y in src

    four_lines = _wrap('one two three four', 2)
    assert len(four_lines) == 4
    last_tag_y = tag_y + tag_step * (len(four_lines) - 1)
    assert last_tag_y == 340
    assert last_tag_y >= bullet_y
