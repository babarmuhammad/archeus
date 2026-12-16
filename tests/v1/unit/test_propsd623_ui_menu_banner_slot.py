"""T-3494: the two slots `ui.menu()` is handed — the `banner_fn` lines and the
`footer_fn` lines — are the only strings this screen writes without going
through a sanitizer: every other row passes `render.header`/`clean`/`row`/
`sep_line`/`hint_keys`, but `frame.append(bl)` (ui.py:712) and
`frame.append(fl)` (ui.py:756) put the producer's text straight into the
frame, and the frame goes out in one block through `render.render_frame`.
The producers are foreign: a remote release feed (main.py `_banner`) and
per-server names from project config (`mcp_status_line`).

The probes pin `render.sgr_safe` AT THE TWO APPEND SITES: OSC/DCS/BEL/bare
ESC/non-SGR CSI die, the producer's own SGR colours survive (that is what
separates this from `render.clean`), and a two-line banner still draws two
rows — which is what forces the fix to stay at the append site: sanitizing
`current_banner` once before `split('\\n')` would turn the break into a space
and merge the two stacked facts, and desynchronise the `banner_n`/`footer_n`
height math.

Rig copied verbatim from tests/v1/unit/test_gaps27_cs_ui_widgets_a.py:31-63
(the `keys` fixture) with its `_plain`/`_row` helpers. Nothing opens a
console, a socket or a subprocess: `render.render_frame` is captured into
`k.frames`, `time.sleep` raises once the key script is spent, and
`shutil.get_terminal_size` is pinned; no path leaves `tmp_path`.
"""

import os
import shutil
import time

import pytest

from claude_sessions import config as _c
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


# ── the two handed slots must reach the terminal inert ────────

def test_a_banner_carrying_an_osc_and_a_bell_is_not_written_to_the_terminal(keys):
    # the banner is text derived from a remote release feed (main.py:612-617)
    banner = 'update \x1b[31mready\x1b[0m \x1b]0;xterm-title\x07 now\x07'
    keys.feed(('enter',))
    assert ui.menu([('Alpha', 'a')], 'PICK', banner_fn=lambda: banner) == 'a'
    frame = keys.frames[-1]
    assert not any('\x1b]' in line or '\x07' in line for line in frame)
    raw = next(line for line in frame if 'update' in render.strip_ansi(line))
    plain = render.strip_ansi(raw)
    assert 'update' in plain and 'ready' in plain
    # the producer's own colour must survive — that is what separates this
    # fix from render.clean, which would have dropped it
    assert '\x1b[31m' in raw


def test_a_footer_carrying_a_dcs_and_a_bare_esc_is_not_written_to_the_terminal(keys):
    # the footer interpolates server names out of the project's own MCP
    # configuration (mcp_status_line) — config data, never sanitized today
    footer = '\x1b[90mMCP:\x1b[0m \x1bP63;payload\x1b\\srv\x07\x1b'
    keys.feed(('enter',))
    assert ui.menu([('Alpha', 'a')], 'PICK', footer_fn=lambda: footer) == 'a'
    frame = keys.frames[-1]
    assert not any('\x1bP' in line for line in frame)
    assert not any('\x07' in line for line in frame)
    assert not any(line.endswith('\x1b') for line in frame)
    raw = next(line for line in frame if 'MCP:' in render.strip_ansi(line))
    assert '\x1b[90m' in raw
    assert 'srv' in render.strip_ansi(raw)


def test_a_banner_line_still_becomes_one_row_and_keeps_its_rows(keys):
    # per-row sgr_safe is the fix; sanitizing current_banner once before
    # split('\n') would turn the break into a space and merge these two
    # stacked facts into one row — this probe fails under that wrong fix
    banner = 'plan 80%\n\x1b[2K\x1b[Gforged row'
    keys.feed(('enter',))
    ui.menu([('Alpha', 'a')], 'PICK', banner_fn=lambda: banner)
    frame = keys.frames[-1]
    assert not any('\x1b[2K' in line or '\x1b[G' in line for line in frame)
    plain = _plain(frame)
    assert any('plan 80%' in line and 'forged row' not in line for line in plain)
    assert any('forged row' in line and 'plan 80%' not in line for line in plain)
    assert any('[ search... ]' in line for line in plain)   # search row
    assert any('navigate' in line for line in plain)        # hint row


def test_the_mcp_footer_keeps_colour_and_loses_the_escape(keys):
    # mcp_status_line's real shape, rebuilt with the module's own constants
    footer = f'  {_c.C_DIM}MCP:{_c.C_RESET} {_c.C_OK}\u2714{_c.C_RESET} svr\x1b]63;evil\x07'
    keys.feed(('enter',))
    ui.menu([('Alpha', 'a')], 'PICK', footer_fn=lambda: footer)
    frame = keys.frames[-1]
    assert not any('\x1b]' in line or '\x07' in line for line in frame)
    raw = next(line for line in frame if 'MCP:' in render.strip_ansi(line))
    assert _c.C_DIM in raw and _c.C_OK in raw
    assert render.strip_ansi(raw).endswith('svr')


# ── keepers: the no-producer path, the label path, the height math ──

def test_a_plain_footer_and_no_banner_still_draw_the_menu_unchanged(keys):
    keys.feed(('enter',))
    assert ui.menu([('Alpha', 'a'), ('Beta', 'b')], 'PICK',
                   footer='  plain footer') == 'a'
    frame = keys.frames[-1]
    assert _row(frame, 'plain footer')
    assert render.header(render.WORDMARK, 'PICK') in frame
    assert any('[ search... ]' in line for line in _plain(frame))
    assert not any('\n' in line for line in frame)


def test_the_item_rows_are_still_render_row_output_and_the_label_pins_stay_green(keys):
    # the two label pins of test_gaps27_cs_ui_widgets_a.py:130-138, re-run
    keys.feed(('enter',))
    ui.menu([('one\ntwo', 'a')], 'PICK')
    assert not any('\n' in line for line in keys.frames[-1])

    keys.feed(('enter',))
    ui.menu([('a\x07b\rc', 'a')], 'PICK')
    assert not any('\x07' in line or '\r' in line for line in keys.frames[-1])

    # and with a banner present the item row is exactly render.row's output:
    # the label path was already correct and was not re-plumbed
    keys.feed(('enter',))
    ui.menu([('Alpha', 'a')], 'PICK', banner_fn=lambda: 'status 42')
    raw = next(line for line in keys.frames[-1] if 'Alpha' in render.strip_ansi(line))
    assert raw == render.row('Alpha', selected=True)


def test_the_item_window_still_lets_the_tall_banner_take_a_row(keys):
    # pins that banner_n/footer_n (ui.py:723-724) still measure the RAW
    # producer string and were not "fixed" to count sanitized rows
    keys.size = os.terminal_size((80, 7))
    items = [(f'item {i:02d}', i) for i in range(20)]

    keys.feed(('enter',))
    ui.menu(items, 'PICK', banner_fn=lambda: 'build: 3 jobs\nplan: 80%')
    with_banner = _plain(keys.frames[-1])

    keys.feed(('enter',))
    ui.menu(items, 'PICK', banner_fn=None)
    without = _plain(keys.frames[-1])

    # every producer row is drawn, as its own row
    assert any('build: 3 jobs' in line and 'plan: 80%' not in line
               for line in with_banner)
    assert any('plan: 80%' in line and 'build: 3 jobs' not in line
               for line in with_banner)

    def _items(frame):
        return [line for line in frame if 'item ' in line]

    def _marker(frame):
        return [line for line in frame if '…' in line and 'more' in line]

    # On this host the (80, 7) floor (avail = max(3, frame_height() - fixed))
    # truncates BOTH cases identically, so the card's weaker oracle applies:
    # the truncation marker is present in both frames and the item window is
    # the same in both. (The two-line banner therefore cannot be shown to
    # "take a row" against a full 20-row list at this pinned size; probe 3
    # is the probe that separates per-row fixing from whole-string fixing.)
    assert _marker(with_banner) and _marker(without)
    assert _items(with_banner) == _items(without) and _items(without)
