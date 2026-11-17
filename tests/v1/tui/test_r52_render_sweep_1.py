"""archeus/cli/tui/view.py and the Core-text path it shares with claude_sessions/render.py: every
piece of Core text a screen prints goes through clean(), wrap() or Style.line(). This sweep
drives those helpers with hostile fragments (escapes, C1 controls, bidi marks, zero-width and
combining runs, lone surrogates, control characters, wide CJK, and a one-megabyte field) and
asserts that nothing raw reaches a line, no line is wider than its width in cells, and the
output is bounded. Escape characters are built at runtime from chr(); no escape is written on
a command line."""

import unicodedata

import pytest

from archeus.cli.tui.view import Style, clean_lines, width_of, wrap
from claude_sessions.render import clean

ESC, BEL, ST = chr(27), chr(7), chr(27) + chr(92)
C1_CSI, C1_OSC = chr(0x9b), chr(0x9d)
JOINER = chr(0x200d)

HOSTILE = {
    'clear screen': ESC + '[2J' + ESC + '[H',
    'osc 52 clipboard': ESC + ']52;c;aGk=' + BEL,
    'osc 52 with st': ESC + ']52;c;aGk=' + ST,
    'osc 8 link': ESC + ']8;;http://x.invalid' + BEL + 'link' + ESC + ']8;;' + BEL,
    'c1 csi': C1_CSI + '2J',
    'c1 osc': C1_OSC + '0;owned' + chr(0x9c),
    'bidi override': chr(0x202e) + 'evil' + chr(0x202c),
    'bidi isolate': chr(0x2066) + 'x' + chr(0x2069),
    'zero width space': chr(0x200b) * 3,
    'lone surrogate': 'a' + chr(0xd800) + 'b',
    'nul del bs': 'a' + chr(0) + chr(0x7f) + chr(8) + 'b',
    'cr lf tab': 'a\r\nb\tc\rd',
    'line separator': 'a' + chr(0x2028) + 'b' + chr(0x2029) + 'c',
    'wide cjk': '中文字符' * 4,
    'combining run': 'e' + chr(0x301) * 40,
    'zwj sequence': 'a' + JOINER + 'b',
}

# what a one-line TUI field may carry in the output: printable text only
BAD = set(range(0, 0x20)) | set(range(0x7f, 0xa0)) | {0x2028, 0x2029, 0x202a, 0x202b, 0x202c,
                                                       0x202d, 0x202e, 0x2066, 0x2067,
                                                       0x2068, 0x2069, 0x200e, 0x200f, 0x061c}


def raw_chars(s):
    """Characters in *s* that a terminal would act on rather than show."""
    return [ch for ch in s if ord(ch) in BAD or 0xd800 <= ord(ch) <= 0xdfff
            or (ord(ch) > 0x7f and unicodedata.category(ch) == 'Cf'
                and ch not in (chr(0x200c), chr(0x200d)))]


def plain_style(ascii=False):
    return Style(False, 'dark', ascii)


@pytest.mark.parametrize('name', sorted(HOSTILE))
def test_clean_leaves_no_control_or_bidi_character_of_any_hostile_fragment(name):
    out = clean('before ' + HOSTILE[name] + ' after')
    assert raw_chars(out) == [], (name, out)
    assert '\n' not in out and '\r' not in out


@pytest.mark.parametrize('name', sorted(HOSTILE))
@pytest.mark.parametrize('width', [10, 40])
def test_wrap_keeps_every_line_inside_the_width_in_cells(name, width):
    for line in wrap(HOSTILE[name] * 3, width):
        assert width_of(line) <= width, (name, width, line)
        assert raw_chars(line) == [], (name, line)


@pytest.mark.parametrize('name', sorted(HOSTILE))
@pytest.mark.parametrize('ascii', [False, True], ids=['unicode', 'ascii'])
def test_style_line_is_exactly_the_width_and_carries_no_raw_character(name, ascii):
    out = plain_style(ascii).line(clean(HOSTILE[name]), 24)
    assert width_of(out) == 24, (name, out)
    assert raw_chars(out) == [], (name, out)


def test_a_one_megabyte_field_is_cut_to_the_width_and_cannot_widen_a_line():
    big = 'x' * 1_000_000
    out = plain_style().line(clean(big), 30)
    assert width_of(out) == 30 and len(out) <= 30


def test_a_megabyte_of_zero_width_marks_does_not_grow_one_line_without_bound():
    big = chr(0x301) * 1_000_000
    out = plain_style().line(clean(big), 30)
    assert len(out) <= 30 * 8 + 30, len(out)       # the cut, then the pad to the width


def test_a_megabyte_of_wide_text_is_cut_to_the_width_in_cells():
    big = '中' * 500_000
    out = plain_style().line(clean(big), 30)
    assert width_of(out) == 30


def test_a_field_of_many_lines_is_bounded_by_its_length():
    text = ('word ' * 2000) + '\n' * 1000
    lines = clean_lines(text)
    assert len(lines) <= len(text)
    assert all(raw_chars(x) == [] for x in lines)


def test_a_line_separator_is_a_line_break_to_a_terminal_so_clean_turns_it_into_a_space():
    assert chr(0x2028) not in clean('a' + chr(0x2028) + 'b')
    assert chr(0x2029) not in clean('a' + chr(0x2029) + 'b')


def _inert_through_the_styler(text, width=60):
    out = plain_style().t(text, 'text-2')
    assert raw_chars(out) == [], out
    assert '\n' not in out


@pytest.mark.parametrize('name', sorted(HOSTILE))
def test_a_status_line_of_hostile_core_text_is_inert_on_screen(name):
    from archeus.cli.tui import present as P
    m = {'state': 'EXECUTING', 'tasks': [{'state': 'RUNNING', 'title': HOSTILE[name]},
                                         {'state': 'SUCCEEDED'}]}
    _inert_through_the_styler(P.status_line(m))


@pytest.mark.parametrize('name', sorted(HOSTILE))
def test_a_waiting_question_from_core_is_inert_on_screen(name):
    from archeus.cli.tui import present as P
    m = {'state': 'BLOCKED', 'planning_blocked': {'kind': 'question',
                                                  'questions': [HOSTILE[name]]}}
    _inert_through_the_styler(P.status_line(m))


@pytest.mark.parametrize('name', sorted(HOSTILE))
def test_resource_fields_from_core_are_inert_on_screen(name):
    from archeus.cli.tui import present as P
    for field in P.resource_line({'harness_id': HOSTILE[name], 'model': HOSTILE[name],
                                  'account_id': HOSTILE[name], 'effort': HOSTILE[name]}):
        _inert_through_the_styler(field['value'])


@pytest.mark.parametrize('name', sorted(HOSTILE))
def test_a_state_string_from_core_is_inert_in_its_badge(name):
    from archeus.cli.tui import present as P
    b = P.badge('mission', HOSTILE[name])
    out = plain_style().badge('mission', HOSTILE[name])
    assert raw_chars(out) == [] and b['label'] is not None
