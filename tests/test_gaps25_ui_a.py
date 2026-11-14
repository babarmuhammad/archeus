"""T-1748 · round-28 gap probes for claude_sessions/ui.py, input handling, text layout
and destructive actions. Ranked highest risk first. Each probe names the branch it
catches; existing gaps files (gaps11_ui_a/b, gaps15_ui_a, gaps16_ui_a) and
tests/test_tui_*.py are not repeated.

Probes (file:line at the worktree tip):
 1. ui.py:1561   launch Name cell pads with len(), not display width: a CJK session
                 name fills 18 columns, then gets 9 more spaces -> STRICT XFAIL
 2. ui.py:1570   launch Account cell, same len()-based padding -> STRICT XFAIL
 3. ui.py:1052-1054  automode 'reset' removes the account's autoMode config with no
                 confirm() (every other removal in the product confirms) -> STRICT XFAIL
 4. ui.py:1279 + render.py:50-59  pager row with a raw TAB: disp_width counts '\t' as
                 1 column, the terminal expands it to the next stop -> STRICT XFAIL
 5. ui.py:384, 408-412, 420-423  multiselect with no items: arrows, SPACE, a, n, v and
                 ENTER never index into the empty list
 6. ui.py:1264-1266, 1312-1317, 1296-1297  pager on zero lines with a search that
                 matches nothing: n/p/SPACE/ESC never index into the empty match list
 7. ui.py:489-490, 512-531, 538-547  path_input with no suggestions: TAB, arrows and
                 ENTER on a missing folder never index into the empty suggestion list
 8. ui.py:1327-1339  pager coalesces queued scroll repeats and keeps a queued ENTER
                 for the next iteration instead of dropping it
 9. ui.py:1361, 1376  paths_menu row with a wide-character path fits the frame width

Seams: Sandbox (config tree and terminal size under tmp_path), run_flow (scripted keys),
render.render_frame captured to a list, automode and config functions replaced by fakes.
No real subprocess, no network, no real home directory.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from harness import Sandbox, run_flow, typed, UP, DOWN, RIGHT, ENTER, ESC

from claude_sessions import automode
from claude_sessions import config as _c
from claude_sessions import render, ui
from claude_sessions.ui import launch_options_menu, multiselect, pager, path_input, paths_menu

CJK_NAME = '日本語テスト' * 2
CJK_ACCOUNT = '日本語アカウント'
CJK_PATH = 'C:\\データ\\プロジェクト\\' + 'フォルダ' * 6
LINES = [f'line {i:03d} content' for i in range(20)]
TAB = [b'\t']


def flat(*parts):
    out = []
    for p in parts:
        out.extend(p)
    return out


def _capture(monkeypatch):
    frames = []
    monkeypatch.setattr(render, 'render_frame', frames.append)
    return frames


def _quiet_flash(monkeypatch):
    monkeypatch.setattr(ui, 'flash', lambda *a, **k: None)


def _field_cell(frame_lines, label):
    """The text between '[ ' and ' ]' on the row that starts with `label`."""
    for line in frame_lines:
        plain = render.strip_ansi(line)
        if label in plain and '[ ' in plain:
            m = re.search(r'\[ (.*) \]', plain)
            if m:
                return m.group(1)
    raise AssertionError(f'no {label!r} row with a bracketed cell in the frame')


@pytest.mark.xfail(strict=True, reason=(
    "ui.py:1561 uses f\"{render.trunc(name_val, 18):<18}\": the :<18 pad counts characters, "
    "not display columns, so a 12-character CJK name (24 columns) leaves a 27-column cell "
    "in an 18-column box. The sibling cells use the same pattern."))
def test_launch_name_cell_pads_to_eighteen_display_columns(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    frames = _capture(monkeypatch)
    monkeypatch.setattr(ui, 'text_input', lambda *a, **k: CJK_NAME)
    run_flow(monkeypatch, flat(*([DOWN] * 4), RIGHT, ESC), launch_options_menu, 'proj', is_new=True)
    cell = _field_cell(frames[-1], 'Name')
    assert render.disp_width(cell) == 18


@pytest.mark.xfail(strict=True, reason=(
    "ui.py:1570 uses f\"{render.trunc(al, 18):<18}\" for the Account cell. A CJK account "
    "label of eight characters is 16 columns, and the :<18 pad adds ten more spaces, so "
    "the cell is 26 columns wide in an 18-column box."))
def test_launch_account_cell_pads_to_eighteen_display_columns(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    frames = _capture(monkeypatch)
    accounts = [(CJK_ACCOUNT, str(tmp_path / 'a')), ('work', str(tmp_path / 'b'))]
    run_flow(monkeypatch, flat(*([DOWN] * 5), ESC), launch_options_menu, 'proj',
             is_new=True, account_opts=accounts)
    cell = _field_cell(frames[-1], 'Account')
    assert render.disp_width(cell) == 18


@pytest.mark.xfail(strict=True, reason=(
    "ui.py:1052-1054 calls automode.reset(cfgdir) straight from the menu pick, with no "
    "confirm(). reset removes the account's autoMode block from settings.json, which the "
    "product treats as destructive elsewhere (hooks.py:1319, mcp.py:393 and session_menu.py:589 "
    "all confirm with danger=True)."))
def test_automode_reset_does_not_run_when_the_user_declines(monkeypatch, tmp_path):
    cfgdir = str(tmp_path / 'acct')
    resets = []
    answers = iter([('acct', 'work', cfgdir), 'reset', 'back'])
    monkeypatch.setattr(_c, 'all_config_dirs', lambda: [('work', cfgdir)])
    monkeypatch.setattr(automode, 'default_mode', lambda d=None: None)
    monkeypatch.setattr(automode, 'environment', lambda d=None: [])
    monkeypatch.setattr(automode, 'reset', lambda d=None: resets.append(d) or (True, 'reset'))
    monkeypatch.setattr(ui, 'menu', lambda *a, **k: next(answers))
    monkeypatch.setattr(ui, 'confirm', lambda *a, **k: False)
    _quiet_flash(monkeypatch)
    ui._automode_menu()
    # ui.py:1052-1054 drops the account's autoMode block without asking. A "no" from
    # confirm() must leave it in place.
    assert resets == []


@pytest.mark.xfail(strict=True, reason=(
    "ui.py:1279 fits a transcript line by render.disp_width, which counts a TAB as one "
    "column (render.py:50-59 _char_width, east_asian_width 'N'). A terminal moves a TAB to "
    "the next 8-column stop, so a row that claims 99 columns occupies about 102 and "
    "wraps past the frame edge. render.clean already says tabs become spaces."))
def test_pager_row_with_tab_stays_inside_the_content_width(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    frames = _capture(monkeypatch)
    line = 'x' * 10 + '\t' + 'y' * 85
    run_flow(monkeypatch, ESC, pager, ('T',), [line])
    row = next(ln for ln in frames[0] if 'xxxxxxxxxx' in render.strip_ansi(ln))
    # Expand the tab the way a terminal does (next stop at column 8) and measure.
    assert len(render.strip_ansi(row).expandtabs(8)) <= render.content_width()


def test_multiselect_with_no_items_never_indexes_the_empty_list(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    keys = flat(UP, DOWN, typed(' '), typed('a'), typed('n'), typed('v'), ENTER)
    result, _cap, exhausted = run_flow(monkeypatch, keys, multiselect, [], 'T', view_fn=print)
    assert not exhausted
    assert result == set()


def test_pager_on_zero_lines_survives_a_search_with_no_match(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    _quiet_flash(monkeypatch)
    keys = flat(typed('/'), typed('zz'), ENTER, typed('n'), typed('p'), typed(' '),
                UP, DOWN, ESC, ESC)
    result, cap, exhausted = run_flow(monkeypatch, keys, pager, ('T',), [])
    assert not exhausted
    assert result is None
    assert '0/0' in cap.plain


def test_path_input_with_no_suggestions_survives_every_suggestion_key(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    _quiet_flash(monkeypatch)
    missing = str(tmp_path / 'missing' / 'x')
    keys = flat(TAB, UP, DOWN, ENTER, ESC)
    result, _cap, exhausted = run_flow(monkeypatch, keys, path_input, 'Open', missing)
    assert not exhausted
    assert result is None


def test_pager_keeps_a_queued_enter_after_coalescing_scroll_repeats(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    keys = flat(DOWN, DOWN, DOWN, ENTER)
    result, _cap, exhausted = run_flow(monkeypatch, keys, pager, ('T',), LINES)
    # ui.py:1327-1339 folds the three DOWNs into one redraw and hands ENTER to the next
    # pass. If ENTER were dropped the pager would wait for a key and run out of script.
    assert not exhausted
    assert result is None


def test_paths_menu_row_with_wide_path_fits_the_content_width(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    (tmp_path / 'extra-paths.txt').write_text(CJK_PATH + '\n', encoding='utf-8')
    frames = _capture(monkeypatch)
    run_flow(monkeypatch, ESC, paths_menu, str(tmp_path), 'proj')
    row = next(ln for ln in frames[0] if 'データ' in render.strip_ansi(ln))
    assert render.disp_width(row) <= render.content_width()
