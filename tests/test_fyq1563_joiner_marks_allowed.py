"""Q300 (owner away, recommended option 1): one-line Core text keeps refusing the
characters that hide or reorder text, but allows ZWNJ, ZWJ, LRM and RLM, which real
titles carry (emoji sequences, Persian and Indic words, mixed-direction text)."""
import pytest

from archeus.core.automation import matcher
from archeus.core.domain import entities


@pytest.mark.parametrize('text', [
    'Fix \U0001f469‍\U0001f4bb bug',      # ZWJ inside an emoji sequence
    'Plan می‌خواهم',  # ZWNJ in a Persian word
    'Port 80 ‎to שלום‏',        # LRM and RLM
])
def test_a_title_with_a_joiner_or_direction_mark_is_allowed(text):
    assert not entities.CONTROL.search(text)


@pytest.mark.parametrize('ch', ['‮', '⁦', '​', '⁠', '﻿', '\n', '\x1b'])
def test_hiding_and_reordering_characters_are_still_refused(ch):
    assert entities.CONTROL.search('a' + ch + 'b')


def test_the_matcher_still_scrubs_everything_entities_refuse_and_the_marks():
    # matcher stays import-pure and scrubs a wider set: every character entities refuse
    # plus the joiners and marks, which change nothing a match depends on
    for cp in list(range(0x0, 0x20)) + list(range(0x7f, 0xa0)) + list(range(0x200b, 0x2010)) \
            + list(range(0x202a, 0x202f)) + list(range(0x2060, 0x2065)) + [0xfeff]:
        assert matcher._CONTROL.search(chr(cp)), hex(cp)
