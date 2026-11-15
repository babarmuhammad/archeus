"""T-2005 · render.sgr_safe keeps SGR colour sequences and nothing else an escape can do.

Its callers (ui.flash, the list rows, the file viewer) pass session names and file text
that are not trusted. ESC [ digits ; m is the only sequence that is colour; cursor moves,
screen clears, OSC titles and a bare ESC are commands to the terminal and must go.

Seams: none. sgr_safe is a pure string function.
"""

import pytest

from claude_sessions import render


@pytest.mark.parametrize('seq', ['\x1b[2J', '\x1b[H', '\x1b]0;x\x07', '\x1b[?25l'])
def test_sgr_safe_drops_a_non_sgr_sequence(seq):
    assert render.sgr_safe('a' + seq + 'b') == 'ab'


def test_sgr_safe_drops_a_bare_escape():
    assert render.sgr_safe('a\x1b') == 'a'


def test_sgr_safe_drops_an_unterminated_osc_title():
    assert render.sgr_safe('a\x1b]0;title') == 'a'


@pytest.mark.parametrize('seq', ['\x1b[1;31m', '\x1b[0m', '\x1b[38;5;196m'])
def test_sgr_safe_keeps_colour_sequences(seq):
    assert render.sgr_safe('x' + seq + 'y') == 'x' + seq + 'y'
