"""T-1800: `archeus/cli/tui/_tables.py` is pure data with no branch of its own, so these
probes read it through the functions that lay out a table cell: `view.Style` (line,
badge, and the ASCII map at view.py:28-32) and `claude_sessions.render` (disp_width,
trunc, fit at render.py:50-104). Pinned elsewhere and not repeated: badge fit at
widths 6 and 12, the ASCII badge keeping the Unicode width, the empty state, clean(None),
_columns and wrap limits, a combining mark kept at a wide cut, the Thai mark, the OSC 8
width. Probes 1-7 pass; probe 8 is a strict xfail on render.py:50-54. Nothing here reads
the OS or starts a terminal.
"""

import pytest

from claude_sessions import render
from claude_sessions.config import C_RESET

from archeus.cli.tui import _tables, view


def test_a_cut_coloured_row_keeps_its_reset_and_its_width():
    """view.py:87-93 with render.py:62-91: trunc keeps the ANSI code it passes, appends
    C_RESET once a code was seen, and the padded result is exactly the asked width."""
    out = view.Style(colour=True).line('\x1b[31m' + 'x' * 20, 5)
    assert view.width_of(out) == 5
    assert render.strip_ansi(out) == 'xxxx…'
    assert out.endswith(C_RESET)


def test_an_ascii_row_of_decomposed_text_is_ascii_and_exact_width():
    """view.py:87-93: the ASCII style translates and encodes before fit, so a decomposed
    'e' plus combining mark (no ASCII translation) becomes 'e?' and the row still
    lands on exactly the asked width with no byte an ASCII terminal cannot print."""
    out = view.Style(ascii=True).line('é' * 40, 12)
    assert view.width_of(out) == 12
    assert all(ord(ch) < 128 for ch in out), repr(out)


def test_wide_text_on_an_ascii_terminal_keeps_the_requested_width():
    """view.py:91 `encode('ascii', 'replace')`: each CJK character becomes one '?', one
    column, so a wide label in an ASCII row cannot push the columns after it."""
    assert view.Style(ascii=True).line('汉字漢', 6) == '???   '


def test_tiny_and_negative_widths_on_both_styles():
    """view.py:87-93 with render.py:62-67 and 102-104: a one-column row is the truncation
    mark alone ('…', or '.' on an ASCII terminal, view.py:93), and a width of zero or
    below is an empty row. A negative width must not crash a pad."""
    assert view.Style().line('abc', 1) == '…'
    assert view.Style(ascii=True).line('abc', 1) == '.'
    assert view.Style().line('abc', -3) == ''
    assert view.Style(ascii=True).line('abc', -3) == ''


def test_a_none_state_badge_is_two_columns_and_never_says_none():
    """present.py:21-28 returns label None for a None state, view.py:84-85 falls back to
    the state (None) and t() cleans it to ''. The cell is the '?' glyph and a space:
    the word 'None' must never reach the screen."""
    badge = view.Style().badge('mission', None)
    assert view.width_of(badge) == 2
    assert 'None' not in badge


def test_every_non_ascii_table_character_has_an_ascii_translation():
    """_tables.py string tables (LABELS, CLASSES, TABS and the rest) against view.py:28-32
    `_ASCII`. A character the map lacks reaches an ASCII terminal as '?' (view.py:91), so
    a new label such as 'Stale — re-inspecting' with an untranslated dash would read as a
    question mark on exactly the terminals that need the ASCII style."""
    seen = set()

    def walk(o):
        if isinstance(o, str):
            seen.update(ch for ch in o if ord(ch) >= 128)
        elif isinstance(o, dict):
            for k, v in o.items():
                walk(k)
                walk(v)
        elif isinstance(o, (list, tuple)):
            for x in o:
                walk(x)

    for name in ('DESTINATIONS', 'CONTROL_SECTIONS', 'INSPECTOR_TABS', 'TABS', 'CLASSES',
                 'PRESENTATION', 'LABELS', 'TRIGGERS', 'RULES', 'EDGE_WORDS'):
        walk(getattr(_tables, name))
    assert seen
    assert sorted(ch for ch in seen if ord(ch) not in view._ASCII) == []


def test_a_very_long_cell_is_cut_to_its_width_in_both_styles():
    """render.py:83-91: trunc stops at the limit and never scans the rest, so a 50 000
    character cell costs the same as a short one and still ends in the cut mark. In the
    ASCII style the mark is '.' (view.py:93)."""
    out = view.Style().line('x' * 50000 + '汉', 40)
    assert view.width_of(out) == 40
    assert out == 'x' * 39 + '…'
    assert view.Style(ascii=True).line('汉' * 30000, 10) == '?' * 9 + '.'


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/render.py:50-54 _char_width counts U+200B '
                          'as one column (only combining marks are 0); wcwidth gives 0, and '
                          'clean() at render.py:39-47 keeps it, so a zero-width space in a Core '
                          'title shifts every later cell of its row by one column')
def test_a_zero_width_space_takes_no_column():
    """render.py:50-54: a zero-width format character must count 0 columns, as a terminal
    draws it. Counting 1 pads the row one column short and the columns after it drift."""
    assert render.disp_width('​') == 0
    assert render.disp_width('a​b') == 2
