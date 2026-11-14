"""T-1897: probes for the input and frame widgets of `claude_sessions/ui.py`: menu,
text_input, confirm, multiselect, pager, flash, wait_event, pause and poll_event.
The big screen functions are not touched.

Each strict xfail names its source line. Probes that pass pin an edge that is
already correct. Existing coverage not repeated here: tests/test_gaps11_ui_b.py
(menu no-match fallback, pinned on purpose), tests/test_gaps25_ui_a.py (empty
multiselect, pager on zero lines with a no-match search).

Seams: term.kbhit and term.key_event are replaced by a scripted list of events,
flush_input and the resize check are stubbed, time.sleep raises once the script
is spent so a widget loop cannot spin, shutil.get_terminal_size is pinned, and
render.render_frame is captured to a list. Nothing opens a console, spawns a
process or opens a socket; no path leaves tmp_path.
"""

import os
import shutil
import time

import pytest

from claude_sessions import render, term, ui


class _ScriptEnd(Exception):
    pass


class _Keys:
    def __init__(self):
        self.events = []
        self.frames = []
        self.size = os.terminal_size((80, 24))

    def feed(self, *evs):
        self.events.extend(evs)

    def key_event(self):
        if not self.events:
            raise _ScriptEnd('key script exhausted')
        return self.events.pop(0)

    def sleep(self, secs):
        if secs > 0 and not self.events:
            raise _ScriptEnd('widget loop idles with the key script spent')


@pytest.fixture
def keys(monkeypatch, tmp_path):
    k = _Keys()
    monkeypatch.setattr(term, 'kbhit', lambda: bool(k.events))
    monkeypatch.setattr(term, 'key_event', k.key_event)
    monkeypatch.setattr(ui, 'flush_input', lambda: None)
    monkeypatch.setattr(ui, '_size_changed', lambda: False)
    monkeypatch.setattr(ui, '_pushback', [])
    monkeypatch.setattr(time, 'sleep', k.sleep)
    monkeypatch.setattr(shutil, 'get_terminal_size', lambda *a, **kw: k.size)
    monkeypatch.setattr(render, 'render_frame', k.frames.append)
    monkeypatch.setattr(render, 'invalidate', lambda: None)
    monkeypatch.chdir(tmp_path)
    return k


def _plain(frame):
    return [render.strip_ansi(line) for line in frame]


def _row(frame, text):
    return next(line for line in _plain(frame) if text in line)


def _typed(text):
    return [('char', c) for c in text]


# ── menu ─────────────────────────────────────────────────────

def test_menu_empty_items_enter_and_esc_return_none(keys):
    keys.feed(('enter',))
    assert ui.menu([], 'PICK') is None
    keys.feed(('esc',))
    assert ui.menu([], 'PICK') is None


def test_menu_all_items_disabled_never_returns_a_value(keys):
    keys.feed(('down',), ('up',), ('enter',))
    assert ui.menu([('-----', None), ('-----', None)], 'PICK') is None
    assert any('-----' in line for line in _plain(keys.frames[-1]))


def test_menu_esc_clears_search_before_leaving(keys):
    keys.feed(('char', 'b'), ('esc',), ('esc',))
    assert ui.menu([('Alpha', 'a'), ('Beta', 'b')], 'PICK') is None

    keys.feed(('char', 'b'), ('enter',))
    assert ui.menu([('Alpha', 'a'), ('Beta', 'b')], 'PICK') == 'b'


def test_menu_long_wide_label_truncates_to_content_width(keys):
    keys.feed(('enter',))
    ui.menu([('あ' * 40, 'x')], 'PICK')
    row = _row(keys.frames[-1], 'あ')
    assert render.disp_width(row) == render.content_width()
    assert row.rstrip().endswith('…')


def test_menu_emoji_label_at_narrow_width_fits_the_frame(keys):
    keys.size = os.terminal_size((40, 24))
    keys.feed(('enter',))
    ui.menu([('👍' * 30, 'x')], 'PICK')
    row = _row(keys.frames[-1], '👍')
    assert render.disp_width(row) == 40


def test_menu_zero_width_terminal_uses_the_forty_column_floor(keys):
    keys.size = os.terminal_size((0, 0))
    keys.feed(('enter',))
    assert ui.menu([('Alpha', 'a')], 'PICK') == 'a'
    rows = [line for line in _plain(keys.frames[-1]) if 'Alpha' in line]
    assert rows and all(render.disp_width(line) == 40 for line in rows)


def test_menu_one_row_terminal_still_selects(keys):
    keys.size = os.terminal_size((80, 1))
    keys.feed(('down',), ('enter',))
    assert ui.menu([('Alpha', 'a'), ('Beta', 'b')], 'PICK') == 'b'


@pytest.mark.xfail(strict=True, reason=(
    "ui.py:661 menu hands the label to render.row with no clean(); render.py:262-269 "
    "row only strips ANSI on the selected path, so a newline in a label splits one item "
    "into two terminal rows"))
def test_menu_label_with_newline_draws_one_row(keys):
    keys.feed(('enter',))
    ui.menu([('one\ntwo', 'a')], 'PICK')
    assert not any('\n' in line for line in keys.frames[-1])


@pytest.mark.xfail(strict=True, reason=(
    "ui.py:661 menu passes a label with BEL or CR to render.row uncleaned; render.py:262-269 "
    "keeps them, so the terminal rings or returns the cursor mid-row"))
def test_menu_label_with_bell_and_carriage_return_is_inert(keys):
    keys.feed(('enter',))
    ui.menu([('a\x07b\rc', 'a')], 'PICK')
    assert not any('\x07' in line or '\r' in line for line in keys.frames[-1])


# ── confirm ──────────────────────────────────────────────────

def test_confirm_enter_on_default_is_no(keys):
    keys.feed(('enter',))
    assert ui.confirm('Delete it?') is False


def test_confirm_esc_is_no_and_letter_keys_answer(keys):
    keys.feed(('esc',))
    assert ui.confirm('Delete it?') is False
    keys.feed(('char', 'y'))
    assert ui.confirm('Delete it?') is True
    keys.feed(('char', 'N'))
    assert ui.confirm('Delete it?') is False


def test_confirm_arrow_moves_to_yes_then_enter_confirms(keys):
    keys.feed(('right',), ('enter',))
    assert ui.confirm('Delete it?', danger=True) is True


def test_confirm_one_by_one_terminal_still_answers(keys):
    keys.size = os.terminal_size((1, 1))
    keys.feed(('char', 'y'))
    assert ui.confirm('Q?') is True


# ── text_input ───────────────────────────────────────────────

def test_text_input_esc_returns_none(keys):
    keys.feed(*_typed('abc'), ('esc',))
    assert ui.text_input('Name?') is None


def test_text_input_enter_strips_surrounding_whitespace(keys):
    keys.feed(*_typed('  name  '), ('enter',))
    assert ui.text_input('Name?', default='') == 'name'


def test_text_input_backspace_on_empty_buffer_is_a_no_op(keys):
    keys.feed(('back',), *_typed('a'), ('enter',))
    assert ui.text_input('Name?') == 'a'


def test_text_input_ignores_tab_delete_and_arrows(keys):
    keys.feed(('tab',), ('del',), ('up',), ('left',), *_typed('z'), ('enter',))
    assert ui.text_input('Name?') == 'z'


def test_text_input_prefilled_default_is_editable(keys):
    keys.feed(('back',), *_typed('x'), ('enter',))
    assert ui.text_input('Name?', default='abc') == 'abx'


def test_text_input_backspace_removes_one_wide_character(keys):
    keys.feed(('back',), ('enter',))
    assert ui.text_input('Name?', default='日本') == '日'


def test_text_input_paste_stops_at_newline_and_leaves_the_rest_queued(keys):
    keys.feed(*_typed('ab'), ('enter',), *_typed('c'), ('enter',))
    assert ui.text_input('Name?') == 'ab'
    assert ui.text_input('Name?') == 'c'


def test_text_input_very_long_paste_round_trips(keys):
    text = 'x' * 5000
    keys.feed(*_typed(text), ('enter',))
    assert ui.text_input('Name?') == text


# ── multiselect ──────────────────────────────────────────────

def test_multiselect_duplicate_values_check_together_and_return_once(keys):
    items = [('one', 'v'), ('two', 'v'), ('three', 'w')]
    keys.feed(('char', ' '), ('down',), ('down',), ('char', ' '), ('enter',))
    assert ui.multiselect(items, 'PICK') == {'v', 'w'}
    keys.feed(('char', ' '), ('enter',))
    assert ui.multiselect([('one', 'v'), ('two', 'v')], 'PICK') == {'v'}


def test_multiselect_shows_duplicate_values_both_checked(keys):
    keys.feed(('char', ' '), ('esc',))
    ui.multiselect([('one', 'v'), ('two', 'v')], 'PICK')
    assert '[x] one' in _row(keys.frames[-1], 'one')
    assert '[x] two' in _row(keys.frames[-1], 'two')


def test_multiselect_all_then_none_then_enter_returns_empty_set(keys):
    keys.feed(('char', 'a'), ('char', 'n'), ('enter',))
    assert ui.multiselect([('a', 'a'), ('b', 'b')], 'PICK') == set()


def test_multiselect_esc_returns_none(keys):
    keys.feed(('char', ' '), ('esc',))
    assert ui.multiselect([('a', 'a')], 'PICK') is None


def test_multiselect_empty_items_enter_returns_empty_set(keys):
    keys.feed(('enter',))
    assert ui.multiselect([], 'PICK') == set()


@pytest.mark.xfail(strict=True, reason=(
    "ui.py:398-399 multiselect builds the row from the raw label and passes it to "
    "render.row with no clean(); a newline in the label splits the row, as at ui.py:661"))
def test_multiselect_label_with_newline_draws_one_row(keys):
    keys.feed(('enter',))
    ui.multiselect([('one\ntwo', 'v')], 'PICK')
    assert not any('\n' in line for line in keys.frames[-1])


# ── pager ────────────────────────────────────────────────────

def test_pager_empty_lines_shows_zero_position_and_enter_returns_none(keys):
    keys.feed(('enter',))
    assert ui.pager(('A',), []) is None
    assert any('0/0' in line for line in _plain(keys.frames[-1]))


def test_pager_extra_key_is_returned_to_the_caller(keys):
    keys.feed(('char', 'e'))
    assert ui.pager(('A',), ['x'], extra_keys=('e',)) == 'e'


def test_pager_zero_height_terminal_still_scrolls(keys):
    keys.size = os.terminal_size((80, 0))
    keys.feed(('down',), ('down',), ('down',), ('enter',))
    assert ui.pager(('A',), [f'line {i}' for i in range(20)]) is None


def test_pager_wide_rows_fit_the_content_width(keys):
    keys.size = os.terminal_size((40, 24))
    keys.feed(('enter',))
    ui.pager(('A',), ['日本語' * 30])
    assert render.disp_width(_row(keys.frames[-1], '日本語')) == 40


def test_pager_replacement_characters_render_as_text(keys):
    keys.feed(('enter',))
    ui.pager(('A',), ['bad � bytes'])
    assert any('bad � bytes' in line for line in _plain(keys.frames[-1]))


@pytest.mark.xfail(strict=True, reason=(
    "ui.py:1279 pager writes the raw line through render.fit; a bare carriage return "
    "is not ANSI, survives the clip, and returns the cursor in the middle of the row"))
def test_pager_bare_carriage_return_does_not_break_the_row(keys):
    keys.feed(('enter',))
    ui.pager(('A',), ['ok\rXX'])
    assert not any('\r' in line for line in keys.frames[-1])


# ── flash ────────────────────────────────────────────────────

def test_flash_failure_prints_cross_and_message(keys, capsys):
    ui.flash('Could not save', ok=False, secs=0)
    out = render.strip_ansi(capsys.readouterr().out)
    assert '✘ Could not save' in out


def test_flash_long_message_is_clipped_to_the_row(keys, capsys, monkeypatch):
    monkeypatch.setattr(render, 'screen_active', lambda: True)
    ui.flash('w' * 500, ok=False, secs=0)
    body = render.strip_ansi(capsys.readouterr().out).split('✘ ', 1)[1]
    assert body.endswith('…')
    assert render.disp_width(body) <= render.content_width() - 6


@pytest.mark.xfail(strict=True, reason=(
    "ui.py:131 flash writes the message unchanged; a newline in it (an exception text "
    "passed at accounts.py:410) puts the feedback on two lines"))
def test_flash_message_with_newline_stays_on_one_line(keys, capsys):
    ui.flash('Could not open\nterminal', ok=False, secs=0)
    out = render.strip_ansi(capsys.readouterr().out).strip('\n')
    assert '\n' not in out


# ── wait_event, poll_event, pause ────────────────────────────

def test_wait_event_returns_pushed_back_event_first(keys):
    ui.push_event(('char', 'z'))
    keys.feed(('down',))
    assert ui.wait_event() == ('char', 'z')
    assert ui.wait_event() == ('down',)


def test_wait_event_reports_a_resize_when_no_key_is_pending(keys, monkeypatch):
    monkeypatch.setattr(ui, '_size_changed', lambda: True)
    assert ui.wait_event() == ('resize',)


def test_poll_event_is_none_with_no_key(keys):
    assert ui.poll_event() is None


def test_pause_returns_on_enter_and_on_esc(keys, capsys):
    keys.feed(('char', 'x'), ('esc',))
    ui.pause()
    keys.feed(('char', 'x'), ('enter',))
    ui.pause()
    assert keys.events == []
