"""T-1700: the `_tables` gaps left once test_gaps_cli_tui_tables.py is in place.

`_tables` is pure data, so these probes read it through its consumers (present, view)
and check the layout promises they make: every badge fits a narrow column exactly
(longest labels truncate, never overflow), the ASCII badge keeps the Unicode width,
and an empty state reads as the unknown row. Already pinned there and not repeated:
destination ids and tui keys unique, control section default, tab keys per inspector,
trigger and label tables against Core, badge glyph width, ASCII glyph map, edge pairs.
Nothing here reads the OS.
"""

import pytest

from archeus.cli.tui import present, view
from claude_sessions import render

ST = view.Style()
AT = view.Style(ascii=True)
PAIRS = [(machine, state) for machine in sorted(present.PRESENTATION)
         for state in sorted(present.PRESENTATION[machine])]


@pytest.mark.parametrize('machine,state', PAIRS, ids=['%s.%s' % pair for pair in PAIRS])
def test_every_badge_fits_a_narrow_column_exactly(machine, state):
    """view.py:87-89: Style.line fits to exactly the asked width. The longest labels
    (such as 'Done — verified and reviewed') must truncate inside a narrow slot; an
    overflow pushes every later column of the row out of place."""
    badge = ST.badge(machine, state)
    for width in (6, 12):
        assert render.disp_width(ST.line(badge, width)) == width, (machine, state, width)


@pytest.mark.parametrize('machine,state', PAIRS, ids=['%s.%s' % pair for pair in PAIRS])
def test_the_ascii_badge_keeps_the_unicode_width(machine, state):
    """view.py:108-111 and view.py:75-78: an ASCII terminal gets its own glyph and
    translated label at the same width, or the columns after the badge shift on that
    terminal alone."""
    assert view.width_of(AT.badge(machine, state)) == view.width_of(ST.badge(machine, state))
    assert all(ord(ch) < 128 for ch in AT.line(AT.badge(machine, state), 40))


def test_an_empty_state_is_unknown_and_never_takes_a_real_class():
    """present.py:23-25: '' is not a state Core sends. It must read as the neutral '?'
    row, never as the class of a real state, and the badge keeps its glyph in both
    the Unicode and the ASCII style."""
    for machine in sorted(present.PRESENTATION):
        look = present.present(machine, '')
        assert look['cls'] == 'neutral' and look['glyph'] == '?', machine
        assert ST.glyph(look) == '?' and AT.glyph(look) == '?', machine
