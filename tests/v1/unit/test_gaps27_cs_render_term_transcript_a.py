"""T-1894 probes for claude_sessions/render.py, term.py and transcript.py.

render.py: clean and strip_ansi on OSC 8 hyperlinks and 8-bit C1 controls;
disp_width on wide, combining and zero-width characters; trunc and fit at width
0, 1 and negative, around a wide glyph and an escape sequence; content_width and
frame_height with a zero or missing terminal size; hint_bar and row on control
input.
term.py: key decoding of partial and unknown escape sequences on both decoders,
and the Windows VT and POSIX cbreak setup with the OS calls faked.
transcript.py: non-dict JSON lines, a BOM, a line over max_bytes, view_transcript
over escape sequences and a bad timestamp, and export_transcript on existing
files, traversal names, a missing folder, a secret and a failed write.

Strict xfails (each a source defect, checked with --runxfail):
  render.py:21    _ANSI_RE matches 7-bit escapes only, so strip_ansi keeps an 8-bit CSI
  render.py:59    disp_width counts the 8-bit CSI and its parameters as columns
  render.py:90    trunc closes an open SGR run but not an OSC 8 hyperlink it cut
  term.py:81      the Windows decoder turns a console code-page byte above 127 into a C1 char
  transcript.py:174  view_transcript hands raw message text, escapes included, to the pager
  transcript.py:219  export_transcript writes message text unredacted
  transcript.py:232  export_transcript leaves an empty file when the write fails

Every path is under tmp_path. Terminal size, stdin, termios, tty, ctypes, atexit,
stats and the pager are faked; no process is spawned and no socket is opened.
"""

import atexit
import json
import os
import re
import sys
import types

import pytest

from claude_sessions import config as _c
from claude_sessions import render as r
from claude_sessions import stats as stats_mod
from claude_sessions import store
from claude_sessions import term
from claude_sessions import transcript as tx
from claude_sessions import ui

FAKE_KEY = 'sk-ant-api03-EXAMPLEKEYEXAMPLEKEY0000'


@pytest.fixture(autouse=True)
def _no_env_size(monkeypatch):
    monkeypatch.delenv('COLUMNS', raising=False)
    monkeypatch.delenv('LINES', raising=False)


def _size(monkeypatch, value):
    monkeypatch.setattr(os, 'get_terminal_size', lambda *a, **k: value)


# ── render: clean, strip_ansi, width ─────────────────────────

def test_clean_removes_osc8_hyperlink_and_keeps_its_text():
    link = '\x1b]8;;https://example.invalid/\x07label\x1b]8;;\x07'
    assert r.clean(link) == 'label'
    st = '\x1b]8;;https://example.invalid/\x1b\\label\x1b]8;;\x1b\\'
    assert r.clean(st) == 'label'
    assert r.strip_ansi(st) == 'label'


def test_clean_non_str_input_is_stringified():
    assert r.clean(42) == '42'
    assert r.clean(3.5) == '3.5'


def test_clean_removes_8bit_csi_before_text():
    assert r.clean('\x9b1;31mR\x9b0mok') == 'Rok'


def test_disp_width_of_wide_combining_and_zero_width_characters():
    assert r.disp_width('中') == 2
    assert r.disp_width('😀') == 2
    assert r.disp_width('é') == 1
    assert r.disp_width('​') == 0
    assert r.disp_width('‍') == 0
    assert r.disp_width('\U0001F1EE\U0001F1F9') == 2


def test_disp_width_of_a_bare_esc_and_an_sgr_run():
    assert r.disp_width('\x1b[1;31m\x1b[0m') == 0
    assert r.disp_width('\x1b]8;;u\x07x') == 1


def test_trunc_width_zero_and_negative_is_empty():
    assert r.trunc('abc', 0) == ''
    assert r.trunc('abc', -3) == ''
    assert r.fit('abc', -1) == ''


def test_trunc_width_one_keeps_only_the_ellipsis():
    assert r.trunc('abc', 1) == '…'
    assert r.trunc('中文', 1) == '…'
    assert r.disp_width(r.fit('中文', 1)) == 1


def test_trunc_never_splits_a_wide_glyph():
    out = r.trunc('a中b', 2)
    assert out == 'a…'
    assert r.disp_width(out) == 2


def test_trunc_keeps_an_escape_before_the_cut_and_resets_after():
    out = r.trunc('\x1b[31mabcdef', 4)
    assert out == f'\x1b[31mabc…{_c.C_RESET}'


def test_trunc_drops_an_escape_that_lies_after_the_cut():
    assert r.trunc('abcd\x1b[31mef', 3) == 'ab…'


def test_fit_pads_to_exact_width_around_sgr():
    out = r.fit('\x1b[1mhi\x1b[0m', 5)
    assert r.disp_width(out) == 5
    assert r.strip_ansi(out).rstrip() == 'hi'


def test_trunc_of_a_surrogate_pair_does_not_raise():
    out = r.trunc('😀abc', 3)
    assert isinstance(out, str)


# ── render: terminal size 0 or missing ───────────────────────

def test_content_width_with_zero_size_keeps_the_forty_column_floor(monkeypatch):
    _size(monkeypatch, os.terminal_size((0, 0)))
    assert r.content_width() >= 40


def test_content_width_with_no_size_falls_back_to_80(monkeypatch):
    _size(monkeypatch, None)
    assert r.content_width() == 79


def test_content_width_never_below_forty(monkeypatch):
    _size(monkeypatch, os.terminal_size((20, 5)))
    assert r.content_width() == 40


def test_frame_height_with_zero_rows_is_a_non_negative_int(monkeypatch):
    _size(monkeypatch, os.terminal_size((80, 0)))
    assert isinstance(r.frame_height(), int) and r.frame_height() >= 0


def test_frame_height_with_no_size_is_24(monkeypatch):
    _size(monkeypatch, None)
    assert r.frame_height() == 24


# ── render: hint_keys, hint_bar, row ─────────────────────────

def test_hint_keys_drops_whole_items_at_narrow_width(monkeypatch):
    _size(monkeypatch, os.terminal_size((40, 10)))
    pairs = [(f'k{i}', f'label{i}words') for i in range(8)]
    plain = r.strip_ansi(r.hint_keys(pairs))
    assert r.disp_width(plain) <= 40
    assert '…' not in plain
    allowed = {k for k, _ in pairs} | {lbl for _, lbl in pairs}
    assert all(tok in allowed or re.fullmatch(r'\+\d+', tok) for tok in plain.split())
    assert re.search(r'\+\d+', plain)


def test_hint_bar_strips_control_input():
    plain = r.strip_ansi(r.hint_bar('a\x1b[2Jb\nc\x07'))
    assert plain.strip() == 'ab c'


def test_row_selected_strips_inner_colour_and_fills_the_width(monkeypatch):
    _size(monkeypatch, os.terminal_size((80, 24)))
    out = r.row('\x1b[31mhi\x1b[0m', selected=True)
    assert out.startswith(_c.C_SEL_BG)
    assert r.disp_width(out) == 79
    assert 'hi' in r.strip_ansi(out)


# ── render: strict xfails ────────────────────────────────────

@pytest.mark.xfail(strict=True, reason="render.py:21 _ANSI_RE matches only 7-bit ESC [ sequences, "
                   "so strip_ansi keeps an 8-bit CSI (clean at render.py:30-35 removes it)")
def test_strip_ansi_removes_8bit_csi():
    assert r.strip_ansi('\x9b31mred') == 'red'


@pytest.mark.xfail(strict=True, reason="render.py:59 disp_width counts the 8-bit CSI \\x9b and its "
                   "parameters as columns (6 extra) because render.py:21 does not match them")
def test_disp_width_ignores_8bit_csi():
    assert r.disp_width('\x9b31mred') == 3


@pytest.mark.xfail(strict=True, reason="render.py:90-91 trunc appends C_RESET (SGR) after a cut but "
                   "not the OSC 8 close, so a hyperlink cut mid-label stays open on the line")
def test_trunc_closes_an_osc8_hyperlink_it_cut():
    out = r.trunc('\x1b]8;;https://example.invalid/\x07linktext\x1b]8;;\x07', 5)
    assert out.count('\x1b]8;') % 2 == 0


# ── term: partial and unknown sequences, both decoders ───────

class _Feed:
    """Scripted bytes for getch and the timed read. Past the end both return b''."""

    def __init__(self, data):
        self.data = list(data)

    def getch(self):
        return bytes([self.data.pop(0)]) if self.data else b''

    def timeout(self, _secs):
        return bytes([self.data.pop(0)]) if self.data else b''

    def install(self, monkeypatch, backend):
        monkeypatch.setattr(term, 'BACKEND', backend)
        monkeypatch.setattr(term, 'getch', self.getch)
        monkeypatch.setattr(term, '_getch_timeout', self.timeout)
        return self


def test_posix_bare_esc_at_end_of_input_is_esc(monkeypatch):
    _Feed(b'\x1b').install(monkeypatch, 'posix')
    assert term.key_event() == ('esc',)


def test_posix_esc_bracket_then_silence_is_esc(monkeypatch):
    feed = _Feed(b'\x1b[').install(monkeypatch, 'posix')
    assert term.key_event() == ('esc',)
    assert feed.data == []


def test_posix_partial_csi_yields_nothing_and_no_stray_char(monkeypatch):
    feed = _Feed(b'\x1b[1').install(monkeypatch, 'posix')
    assert term.key_event() is None
    assert feed.data == []
    assert term.key_event() is None


def test_posix_modified_delete_is_ignored_and_next_key_intact(monkeypatch):
    _Feed(b'\x1b[3;5~x').install(monkeypatch, 'posix')
    assert term.key_event() is None
    assert term.key_event() == ('char', 'x')


def test_posix_unknown_ss3_final_is_ignored(monkeypatch):
    _Feed(b'\x1bOZx').install(monkeypatch, 'posix')
    assert term.key_event() is None
    assert term.key_event() == ('char', 'x')


def test_posix_utf8_lead_without_continuation_is_ignored(monkeypatch):
    _Feed(b'\xff').install(monkeypatch, 'posix')
    assert term.key_event() is None


def test_posix_end_of_input_is_none(monkeypatch):
    _Feed(b'').install(monkeypatch, 'posix')
    assert term.key_event() is None


def test_windows_unknown_extended_key_is_ignored(monkeypatch):
    _Feed(b'\x00\x3bx').install(monkeypatch, 'windows')
    assert term.key_event() is None
    assert term.key_event() == ('char', 'x')


def test_windows_home_key_is_ignored_and_escape_maps(monkeypatch):
    _Feed(b'\xe0\x47\x1b').install(monkeypatch, 'windows')
    assert term.key_event() is None
    assert term.key_event() == ('esc',)


@pytest.mark.xfail(strict=True, reason="term.py:81-83 msvcrt.getch returns the console code-page "
                   "byte, and chr() maps it as Latin-1, so a non-ASCII key yields a C1 control")
def test_windows_non_ascii_key_never_becomes_a_c1_control(monkeypatch):
    _Feed(b'\x82').install(monkeypatch, 'windows')
    ev = term.key_event()
    assert ev is None or not (0x80 <= ord(ev[1]) <= 0x9f)


# ── term: VT and cbreak setup, OS calls faked ────────────────

class _Box:
    def __init__(self):
        self.value = 0


class _Kernel32:
    def __init__(self, get_ok=1, set_ok=1):
        self.get_ok, self.set_ok = get_ok, set_ok
        self.asked = None
        self.set_mode = None

    def GetStdHandle(self, which):
        self.asked = which
        return 7

    def GetConsoleMode(self, _handle, ref):
        ref.value = 0x3
        return self.get_ok

    def SetConsoleMode(self, _handle, mode):
        self.set_mode = mode
        return self.set_ok


def _fake_ctypes(k32):
    return types.SimpleNamespace(c_ulong=_Box, byref=lambda box: box,
                                 windll=types.SimpleNamespace(kernel32=k32))


def test_enable_vt_windows_adds_virtual_terminal_flag(monkeypatch):
    k32 = _Kernel32()
    monkeypatch.setitem(sys.modules, 'ctypes', _fake_ctypes(k32))
    monkeypatch.setattr(term, 'WINDOWS', True)
    assert term.enable_vt() is True
    assert k32.asked == -11
    assert k32.set_mode == 0x7


def test_enable_vt_windows_without_a_console_returns_false(monkeypatch):
    k32 = _Kernel32(get_ok=0)
    monkeypatch.setitem(sys.modules, 'ctypes', _fake_ctypes(k32))
    monkeypatch.setattr(term, 'WINDOWS', True)
    assert term.enable_vt() is False
    assert k32.set_mode is None


def test_enable_vt_windows_when_set_fails_returns_false(monkeypatch):
    k32 = _Kernel32(set_ok=0)
    monkeypatch.setitem(sys.modules, 'ctypes', _fake_ctypes(k32))
    monkeypatch.setattr(term, 'WINDOWS', True)
    assert term.enable_vt() is False


def test_enable_vt_posix_saves_once_and_restores_once(monkeypatch):
    calls = []
    registered = []
    fake_termios = types.SimpleNamespace(
        TCSADRAIN=1,
        tcgetattr=lambda fd: calls.append(('get', fd)) or ['saved'],
        tcsetattr=lambda fd, when, attrs: calls.append(('set', fd, when, attrs)))
    fake_tty = types.SimpleNamespace(setcbreak=lambda fd: calls.append(('cbreak', fd)))
    monkeypatch.setattr(term, 'WINDOWS', False)
    monkeypatch.setattr(term, 'termios', fake_termios, raising=False)
    monkeypatch.setattr(term, 'tty', fake_tty, raising=False)
    monkeypatch.setattr(term, '_saved_tty', None)
    monkeypatch.setattr(atexit, 'register', lambda fn: registered.append(fn))
    monkeypatch.setattr(sys, 'stdin', types.SimpleNamespace(fileno=lambda: 0))

    assert term.enable_vt() is True
    assert term.enable_vt() is True
    assert calls == [('get', 0), ('cbreak', 0)]
    assert registered == [term.restore]

    term.restore()
    assert calls[-1] == ('set', 0, 1, ['saved'])
    n = len(calls)
    term.restore()
    assert len(calls) == n


# ── transcript: parsing ──────────────────────────────────────

def _user(text, **extra):
    return json.dumps({'type': 'user', 'message': {'role': 'user', 'content': text}, **extra})


def _assistant(text):
    return json.dumps({'type': 'assistant',
                       'message': {'role': 'assistant',
                                   'content': [{'type': 'text', 'text': text}]}})


def test_non_dict_json_lines_are_skipped_around_real_records(tmp_path):
    path = tmp_path / 'session.jsonl'
    path.write_text('\n'.join(['[1, 2]', '"text"', 'null', '42', '',
                               _user('first'), '{broken', _assistant('second')]) + '\n',
                    encoding='utf-8')
    got = [(m['role'], m['text']) for m in tx.iter_transcript(path)]
    assert got == [('user', 'first'), ('assistant', 'second')]


def test_bom_on_first_line_keeps_the_record(tmp_path):
    path = tmp_path / 'session.jsonl'
    path.write_bytes(('﻿' + _user('hello') + '\n').encode('utf-8'))
    assert [m['text'] for m in tx.iter_transcript(path)] == ['hello']


def test_max_bytes_stops_before_a_huge_line(tmp_path):
    path = tmp_path / 'session.jsonl'
    small = _user('small')
    path.write_text(small + '\n' + _user('x' * 2_000_000) + '\n', encoding='utf-8')
    got = tx.iter_transcript(path, max_bytes=len(small) + 10)
    assert [m['text'] for m in got] == ['small']


def test_view_transcript_survives_a_non_string_timestamp(tmp_path, monkeypatch):
    path = tmp_path / 'session.jsonl'
    path.write_text(_user('hi', timestamp=12345) + '\n', encoding='utf-8')
    captured = []
    monkeypatch.setattr(store, 'transcript_path', lambda proj, sid: str(path))
    monkeypatch.setattr(stats_mod, 'get_session_stats_cached', lambda p: {})
    monkeypatch.setattr(tx, 'load_name', lambda proj, sid: 'Demo')
    monkeypatch.setattr(ui, 'pager', lambda crumbs, lines, **kw: captured.append(list(lines)))
    tx.view_transcript(tmp_path, 'sid', 'proj', None)
    assert any('hi' in r.strip_ansi(ln) for ln in captured[0])


@pytest.mark.xfail(strict=True, reason="transcript.py:174-176 wraps raw message text without "
                   "render.clean and ui.py pager writes the lines verbatim, so an OSC or erase "
                   "sequence in a message reaches the terminal")
def test_view_transcript_does_not_pass_escape_sequences_to_the_pager(tmp_path, monkeypatch):
    path = tmp_path / 'session.jsonl'
    text = 'before\x1b]52;c;ZXhhbXBsZQ==\x07middle\x1b[2Jafter'
    path.write_text(_user(text) + '\n', encoding='utf-8')
    captured = []
    monkeypatch.setattr(store, 'transcript_path', lambda proj, sid: str(path))
    monkeypatch.setattr(stats_mod, 'get_session_stats_cached', lambda p: {})
    monkeypatch.setattr(tx, 'load_name', lambda proj, sid: 'Demo')
    monkeypatch.setattr(ui, 'pager', lambda crumbs, lines, **kw: captured.append(list(lines)))
    tx.view_transcript(tmp_path, 'sid', 'proj', None)
    joined = '\n'.join(captured[0])
    assert '\x1b]' not in joined
    assert '\x1b[2J' not in joined


# ── transcript: export ───────────────────────────────────────

@pytest.fixture
def export_env(tmp_path, monkeypatch):
    proj = tmp_path / 'proj'
    proj.mkdir()
    jsonl = tmp_path / 'session.jsonl'
    opened = []
    monkeypatch.setattr(store, 'transcript_path', lambda p, sid: str(jsonl))
    monkeypatch.setattr(stats_mod, 'get_session_stats_cached', lambda p: {})
    monkeypatch.setattr(tx, 'load_name', lambda p, sid: 'Demo')
    monkeypatch.setattr(tx, 'open_in_editor', lambda path: opened.append(path))

    def write(*texts):
        jsonl.write_text('\n'.join(_user(t) for t in texts) + '\n', encoding='utf-8')
        return jsonl

    write.proj = proj
    write.opened = opened
    return write


def test_export_never_overwrites_an_existing_file(export_env, tmp_path):
    export_env('hello')
    proj = export_env.proj
    existing = proj / 'claude-session-Demo.md'
    existing.write_text('KEEP', encoding='utf-8')
    ok, msg = tx.export_transcript(proj, 'sid', str(proj))
    assert ok, msg
    assert existing.read_text(encoding='utf-8') == 'KEEP'
    others = [p for p in proj.glob('claude-session-Demo-*.md')]
    assert len(others) == 1
    assert 'hello' in others[0].read_text(encoding='utf-8')
    assert export_env.opened == [str(others[0])]


def test_export_name_traversal_stays_in_the_chosen_folder(export_env, tmp_path, monkeypatch):
    export_env('hi')
    proj = export_env.proj
    monkeypatch.setattr(tx, 'load_name', lambda p, sid: '../../escape')
    ok, _ = tx.export_transcript(proj, 'sid', str(proj))
    assert ok
    assert not (tmp_path / 'escape.md').exists()
    assert list(proj.glob('claude-session-escape*.md'))
    assert all(p.parent == proj for p in tmp_path.rglob('*.md'))


def test_export_falls_back_to_the_store_folder_without_a_project_path(export_env, tmp_path):
    export_env('hi')
    proj = export_env.proj
    ok, _ = tx.export_transcript(proj, 'sid', str(tmp_path / 'missing'))
    assert ok
    assert list(proj.glob('claude-session-Demo.md'))


def test_export_keeps_message_text_and_roles(export_env):
    export_env('plain words')
    ok, _ = tx.export_transcript(export_env.proj, 'sid', str(export_env.proj))
    assert ok
    body = (export_env.proj / 'claude-session-Demo.md').read_text(encoding='utf-8')
    assert '### User' in body and 'plain words' in body


@pytest.mark.xfail(strict=True, reason="transcript.py:219-222 writes message text verbatim, "
                   "while claude_md.py, brief.py and events.py pass text through "
                   "archeus.core.redact.redact")
def test_export_redacts_a_secret_in_message_text(export_env):
    export_env(f'use this key {FAKE_KEY} for the call')
    ok, _ = tx.export_transcript(export_env.proj, 'sid', str(export_env.proj))
    assert ok
    body = (export_env.proj / 'claude-session-Demo.md').read_text(encoding='utf-8')
    assert FAKE_KEY not in body


@pytest.mark.xfail(strict=True, reason="transcript.py:232-238 creates the file with 'x' before "
                   "writing, so a write that raises (a lone surrogate in the text) leaves an "
                   "empty claude-session file behind")
def test_failed_export_leaves_no_file_behind(export_env):
    export_env('bad \ud800 text')
    ok, _ = tx.export_transcript(export_env.proj, 'sid', str(export_env.proj))
    assert not ok
    assert list(export_env.proj.glob('claude-session-*')) == []
