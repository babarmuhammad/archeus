"""R52 probes for archeus/cli/tui: the text helpers every screen uses on Core's replies
(view.clean, clean_lines, wrap, the column cut), and the pure screen helpers that take a
reply row (screens.group_of, clean_title, dest). Replies are built here in the shapes a
Core reply can take: missing keys, non-text, huge strings, control sequences, surrogates,
wide and zero-width characters, and empty lists. Pure functions only: no terminal, no
network, no Core. The screen functions that need a whole app are left to the existing
tests in this folder.
"""

import pytest

from archeus.cli.tui import screens, view


CONTROL_SEQUENCES = ['\x1b[31mred\x1b[0m', '\x1b]0;title\x07tail', '\x07bell', 'a\x1bPdcs\x1b\\b',
                     'x\x1b[2Jy', '\x9b31m', 'line\rreturn', 'tab\tstop']


@pytest.mark.parametrize('text', CONTROL_SEQUENCES)
def test_no_control_sequence_survives_the_screen_text(text):
    out = view.clean_lines(text)
    assert all('\x1b' not in x and '\x07' not in x and '\x9b' not in x and '\r' not in x
               for x in out)


@pytest.mark.parametrize('value', [None, '', 5, 0.5, True, ['a', 'b'], {'k': 'v'}])
def test_a_non_text_reply_value_becomes_text_without_a_crash(value):
    assert all(isinstance(x, str) for x in view.clean_lines(value))
    assert isinstance(view.clean(value), str)


def test_a_lone_surrogate_in_a_reply_is_dropped_not_raised():
    got = view.clean('a\ud800b')
    assert got == 'ab'


def test_an_empty_reply_is_one_blank_line_and_wraps_to_one_blank_row():
    assert view.clean_lines('') == ['']
    assert view.wrap('', 20) == ['']
    assert view.wrap(None, 20) == ['']


def test_a_long_reply_wraps_to_the_width_and_loses_no_text():
    text = 'word ' * 4000
    lines = view.wrap(text, 40)
    assert all(view.width_of(x) <= 40 for x in lines)
    assert ' '.join(' '.join(lines).split()) == 'word ' * 3999 + 'word'


def test_wide_characters_are_cut_by_columns_not_by_characters():
    text = '日' * 300                    # CJK: two columns each
    lines = view.wrap(text, 20)
    assert all(view.width_of(x) <= 20 for x in lines)
    assert ''.join(lines) == text


def test_zero_width_characters_do_not_break_the_wrap_or_the_text():
    text = 'a​' * 200 + 'end'
    lines = view.wrap(text, 30)
    assert ''.join(lines).replace('​', '') == 'a' * 200 + 'end'


def test_a_mission_row_with_its_state_is_grouped_and_an_unknown_state_is_not_a_crash():
    names = {g for g, _t, _c in screens.WORK_GROUPS} | {'ended'}
    assert screens.group_of({'id': 'm1', 'state': 'EXECUTING'}, set()) in names
    assert screens.group_of({'id': 'm1', 'state': 'NO_SUCH_STATE'}, set()) == 'ended'


def test_a_mission_row_waiting_for_the_user_is_in_the_needs_group():
    row = {'id': 'm1', 'state': 'APPROVAL_REQUIRED'}
    assert screens.group_of(row, {'m1'}) == 'needs'


def test_a_destination_id_that_is_not_known_is_an_error_not_a_silent_default():
    with pytest.raises(StopIteration):
        screens.dest('not_a_destination')


@pytest.mark.xfail(strict=True, reason='archeus/cli/tui/screens.py:group_of, line 446, a '
                   'mission row from Core with no `state` key raises KeyError and takes the '
                   'whole Work screen down, where one row should be shown as unknown')
def test_a_mission_row_without_a_state_is_shown_not_raised():
    assert screens.group_of({'id': 'm1'}, set()) == 'ended'
