"""T-2064 (P20): probes for claude_sessions/render.py (clean, clean_block, sgr_safe, trunc,
fit, disp_width, header), claude_sessions/diffview.py (diff title, CR in diffed text,
snapshot timestamps), and the input and drawn-text paths that carry untrusted text:
term._decode_utf8, term._decode_windows, ui.confirm and ui.path_input.

Passing probes pin edges that already hold. Each strict xfail names the source line it
lands on. Earlier probes already cover ESC in diff text, a huge diff line, OSC 8 links,
8-bit CSI in clean, the bad-UTF-8 byte consumption (pinned on purpose by test_gaps13_term_a)
and cp1252 keys on Windows; this file does not repeat them.

Seams: getch and the timed read are scripted bytes, the Windows console code page is a
fake ctypes, render_frame and wait_event are captured or scripted, and snapshots live under
tmp_path. No process, no socket, no real terminal.
"""

import ctypes
import os
from types import SimpleNamespace

import pytest

from claude_sessions import diffview
from claude_sessions import render
from claude_sessions import term
from claude_sessions import ui


class _Bytes:
    """Scripted bytes for getch and the timed read. Past the end both return b''."""

    def __init__(self, data):
        self.data = list(data)

    def getch(self):
        return bytes([self.data.pop(0)]) if self.data else b''

    def timeout(self, _secs):
        return bytes([self.data.pop(0)]) if self.data else b''

    def install(self, monkeypatch):
        monkeypatch.setattr(term, 'BACKEND', 'posix')
        monkeypatch.setattr(term, 'getch', self.getch)
        monkeypatch.setattr(term, '_getch_timeout', self.timeout)
        return self


@pytest.fixture
def screen(monkeypatch):
    frames = []
    monkeypatch.setattr(ui, 'flush_input', lambda: None)
    monkeypatch.setattr(render, 'render_frame', frames.append)
    monkeypatch.setattr(render, 'invalidate', lambda: None)
    return frames


def _keys(monkeypatch, *evs):
    queue = list(evs)
    monkeypatch.setattr(ui, 'wait_event', lambda: queue.pop(0))


# ── render.clean and sgr_safe: sequences that clean() already removes ───────

def test_clean_drops_8bit_osc_with_bel_or_st_terminator():
    assert render.clean('a\x9d0;title\x07b\x9d0;t\x9cc') == 'abc'


def test_clean_drops_8bit_dcs_string_through_its_st():
    assert render.clean('x\x90q$r\x9cy') == 'xy'


def test_clean_drops_nested_and_unfinished_escapes():
    assert render.clean('a\x1b\x1b[31mb') == 'ab'
    assert render.clean('ab\x1b[') == 'ab'
    assert render.clean('ab\x1b]0;title') == 'ab'


def test_bidi_overrides_and_isolates_are_removed_by_clean_and_clean_block():
    assert render.clean('a‮b⁦c⁩d‬e') == 'abcde'
    assert render.clean_block('a‮b\nc⁩') == 'ab\nc'


def test_zero_width_space_is_dropped_and_emoji_joiner_kept():
    assert render.clean('a​b') == 'ab'
    assert render.clean('👨‍👩') == '👨‍👩'


def test_clean_block_keeps_breaks_and_tabs_and_turns_cr_into_newlines():
    assert render.clean_block('a\r\nb\rc\td') == 'a\nb\nc\td'


def test_sgr_safe_drops_8bit_colour_osc_and_bidi_but_keeps_sgr():
    assert render.sgr_safe('x\x9b31my') == 'xy'
    assert render.sgr_safe('x\x9d0;t\x07y') == 'xy'
    assert render.sgr_safe('a‮b') == 'ab'
    assert render.sgr_safe('a\x1b[1;31mb') == 'a\x1b[1;31mb'


# ── render.trunc and fit: cuts that must not split a unit ───────────────────

def test_trunc_keeps_each_combining_mark_with_its_base():
    out = render.trunc('é' * 5, 3)
    assert out == 'éé…'
    assert render.disp_width(out) == 3


def test_fit_of_a_wide_run_pads_to_the_exact_column_count():
    assert render.fit('中' * 5, 5) == '中中…'
    assert render.fit('中' * 2, 6) == '中中  '


# ── diffview: text that reaches the diff ────────────────────────────────────

def test_carriage_return_in_diffed_text_never_reaches_the_diff_lines():
    out = diffview.colorize(diffview.unified('x\n', 'x\rq\n', 'f'))
    assert not any('\r' in ln for ln in out)


@pytest.mark.xfail(strict=True, reason=(
    "diffview.py:33-36 unified() puts the caller's title into the ---/+++ headers as-is; "
    "a line break in it (claude_md.py:1395 builds the title from a name) splits the header "
    "and the rest reads as a fake '+' line"))
def test_line_break_in_the_diff_title_stays_inside_the_header():
    lines = diffview.unified('a\n', 'b\n', 'x\n+injected')
    assert not any('\n' in ln for ln in lines)


# ── diffview snapshots: non-finite and huge timestamps ──────────────────────

def test_restore_refuses_nan_inf_and_huge_timestamps_and_writes_nothing(tmp_path):
    proj, folder = tmp_path / 'proj', tmp_path / 'folder'
    proj.mkdir()
    folder.mkdir()
    (proj / 'CLAUDE.md').write_text('live\n', encoding='utf-8')
    assert diffview.record(str(proj), str(folder), 'claude_md', 'v1\n', 'live\n')
    for ts in (float('nan'), float('inf'), 10 ** 400):
        assert diffview.read_version(str(proj), str(folder), 'claude_md', ts) == ''
        assert diffview.restore(str(proj), str(folder), 'claude_md', ts) == (
            False, 'that version is no longer on disk')
    assert (proj / 'CLAUDE.md').read_text(encoding='utf-8') == 'live\n'


# ── render.header and disp_width: text that must be inert ───────────────────

@pytest.mark.xfail(strict=True, reason=(
    "render.py:270-275 header() joins its crumbs without clean(), so a project_name "
    "folder name (ui.py:1372, stats.py:766) keeps its escape, line break or bidi override"))
@pytest.mark.parametrize('bad', ['\x1b[2J', '\n', '‮'])
def test_header_crumbs_drop_control_and_bidi_text(bad):
    assert bad not in render.header('ARCHEUS', 'a' + bad + 'b')


@pytest.mark.xfail(strict=True, reason=(
    "render.py:21 _ANSI_RE takes only ? and digits as parameters and no intermediate, so "
    "disp_width (render.py:81-83) counts ESC [ > ..., ESC [ = ... or ESC [ SP q as printable "
    "columns (raw paths: header, sep_line, trunc)"))
@pytest.mark.parametrize('seq', ['\x1b[>0c', '\x1b[=1u', '\x1b[ q'])
def test_disp_width_counts_csi_with_other_markers_as_zero(seq):
    assert render.disp_width(seq) == 0


@pytest.mark.xfail(strict=True, reason=(
    "render.py:21 _ANSI_RE needs an OSC terminator, so trunc (render.py:99-116) keeps an "
    "unfinished ESC ] as one-column text and the cut leaves an open OSC on the screen"))
def test_trunc_does_not_leave_an_unterminated_osc_open():
    assert '\x1b]' not in render.trunc('\x1b]0;' + 'x' * 20, 8)


@pytest.mark.xfail(strict=True, reason=(
    "render.py:50-52 clean, :59-62 clean_block and :69-70 sgr_safe keep a lone surrogate "
    "(only Cf is dropped), so the frame cannot be encoded as UTF-8 and render.py:155-160 _w "
    "drops the whole write"))
def test_lone_surrogate_in_text_is_removed_so_the_frame_encodes():
    for fn in (render.clean, render.clean_block, render.sgr_safe):
        assert '\udc80' not in fn('a\udc80b')


# ── ui: drawn text from the filesystem and from callers ─────────────────────

@pytest.mark.xfail(strict=True, reason=(
    "ui.py:360 confirm() draws its question through render.trunc with no clean(), so an "
    "escape or bidi override in the question (callers pass names and paths) reaches the frame"))
@pytest.mark.parametrize('bad', ['\x1b[2J', '‮'])
def test_confirm_question_is_drawn_as_inert_text(screen, monkeypatch, bad):
    _keys(monkeypatch, ('esc',))
    ui.confirm('Replace' + bad + 'CLAUDE.md?')
    assert not any(bad in ln for frame in screen for ln in frame)


@pytest.mark.xfail(strict=True, reason=(
    "ui.py:502-503 path_input draws each folder name with render.trunc and no clean(); a "
    "folder whose name holds a bidi override (legal on Windows and POSIX) reorders its row"))
def test_path_picker_draws_folder_names_as_inert_text(tmp_path, screen, monkeypatch):
    (tmp_path / 'evil‮reversed').mkdir()
    _keys(monkeypatch, ('esc',))
    ui.path_input('Folder?', str(tmp_path) + os.sep)
    assert not any('‮' in ln for frame in screen for ln in frame)


# ── term: key decoding that keeps whole characters ──────────────────────────

def test_three_and_four_byte_utf8_keys_are_assembled(monkeypatch):
    _Bytes('中'.encode('utf-8')).install(monkeypatch)
    assert term.key_event() == ('char', '中')
    _Bytes('😀'.encode('utf-8')).install(monkeypatch)
    assert term.key_event() == ('char', '😀')


@pytest.mark.xfail(strict=True, reason=(
    "term.py:95-96 and 58-59 decode one console byte at a time; on a cp932 console "
    "msvcrt.getch hands a double-byte character over as two bytes: the lead byte is dropped "
    "and the trail byte decodes alone to U+F8F0, so the typed character never arrives"))
def test_windows_double_byte_character_arrives_as_one_key(monkeypatch):
    feed = _Bytes(b'\x82\xa0')
    monkeypatch.setattr(term, 'getch', feed.getch)
    monkeypatch.setattr(ctypes, 'windll',
                        SimpleNamespace(kernel32=SimpleNamespace(GetConsoleCP=lambda: 932)),
                        raising=False)
    events = [term._decode_windows(), term._decode_windows()]
    assert ('char', 'あ') in events
