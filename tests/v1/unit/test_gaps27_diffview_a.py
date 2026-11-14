"""T-1810: probes for branches of `claude_sessions/diffview.py` that the existing
diffview tests do not name (tests/test_diffview.py, tests/test_gaps12_diffview_a.py,
tests/test_gaps21_diffview_a.py). Each test names its source lines.

diffview.py:34-36   unified: difflib over splitlines(), label in the file headers
diffview.py:39-48   _kinds: '+++ '/'--- ' are headers only before the first hunk, 'diff ' resets
diffview.py:51-60   stat: header lines skipped, +/- counted
diffview.py:63-76   colorize: header, @@, + and - tags, everything else untouched
diffview.py:81-93   show: '(no changes)' branch on raw equality at :85, else stat header and body
diffview.py:96-148  confirm: page = max(4, frame_height - 7) at :112, paging keys at :134-141
diffview.py:162-169 _read_text
diffview.py:181-203 record: writes <key>.<int ts>.prev and <key>.prev at :193-194
diffview.py:228-241 versions
diffview.py:244-254 read_version: '' for a bad ts (:247-249) and for a gone or empty version (:253-254)
diffview.py:270-299 restore: already-at-version at :282-283, undo snapshot at :284, empty-text check at :279

STRICT XFAIL (see each test): show at :85 vs :34-36 (trailing-newline-only change), restore at
:279 with an empty stored version, and record at :189-194 with two records in the same second.

No real home, no git, no subprocess, no socket. Files under tmp_path only. The pager and the
key/frame functions in claude_sessions.ui and render are faked where a test needs them.
"""

import re
import types

import pytest

from claude_sessions import diffview as D
from claude_sessions import render
from claude_sessions import ui

HUNK_RE = re.compile(r'^@@ -\d+(,\d+)? \+\d+(,\d+)? @@$')


@pytest.fixture
def ticking_clock(monkeypatch):
    now = [1_700_000_000.0]

    def tick():
        now[0] += 10
        return now[0]

    monkeypatch.setattr(D, 'time', types.SimpleNamespace(time=tick))
    return now


@pytest.fixture
def frozen_clock(monkeypatch):
    monkeypatch.setattr(D, 'time', types.SimpleNamespace(time=lambda: 1_700_000_000.0))


@pytest.fixture
def fake_ui(monkeypatch):
    """Scripted keys, captured frames and pager lines for show and confirm."""
    frames = []
    pages = []
    events = []

    def pager(crumbs, lines, hint='', header_lines=None, **kw):
        pages.append(list(lines))

    monkeypatch.setattr(ui, 'pager', pager)
    monkeypatch.setattr(ui, 'flush_input', lambda: None)
    monkeypatch.setattr(ui, 'wait_event', lambda: events.pop(0))
    monkeypatch.setattr(render, 'render_frame', lambda lines: frames.append(list(lines)))
    monkeypatch.setattr(render, 'content_width', lambda: 80)
    monkeypatch.setattr(render, 'frame_height', lambda: 0)
    return types.SimpleNamespace(frames=frames, pages=pages, events=events)


def test_equal_inputs_give_an_empty_diff_and_no_colour_lines():
    """diffview.py:34-36 returns [] for equal text; :63-76 colorize of [] is []; :51-60 stat is (0, 0)."""
    assert D.unified('a\nb\n', 'a\nb\n') == []
    assert D.colorize([]) == []
    assert D.stat('a\nb\n', 'a\nb\n') == (0, 0)
    assert D.stat('', '') == (0, 0)


def test_new_file_hunk_header_starts_at_zero():
    """diffview.py:34-36 difflib range form: an empty old side is '-0,0'."""
    lines = D.unified('', 'a\nb\n', 'f')
    assert lines[2] == '@@ -0,0 +1,2 @@'
    assert D.stat('', 'a\nb\n') == (2, 0)


def test_deleting_everything_gives_a_zero_new_side():
    """diffview.py:34-36 and :51-60: an empty new side is '+0,0' and only removals count."""
    lines = D.unified('a\nb\n', '', 'f')
    assert lines[2] == '@@ -1,2 +0,0 @@'
    assert D.stat('a\nb\n', '') == (0, 2)


def test_single_line_hunk_omits_the_count():
    """diffview.py:34-36: difflib writes a one-line range without ',1'."""
    lines = D.unified('a\n', 'b\n', 'f')
    assert '@@ -1 +1 @@' in lines


def test_separate_changes_make_two_hunks_each_with_a_valid_header():
    """diffview.py:34-36 with difflib's default three context lines: two changes 20 lines apart give two hunks."""
    old = ''.join(f'line{i}\n' for i in range(1, 21))
    new = old.replace('line2\n', 'CHANGED2\n').replace('line19\n', 'CHANGED19\n')
    headers = [ln for ln in D.unified(old, new, 'f') if ln.startswith('@@')]
    assert len(headers) == 2
    assert all(HUNK_RE.match(h) for h in headers)


def test_content_line_starting_with_at_signs_is_not_a_hunk():
    """diffview.py:44-45 only a line starting '@@' opens a hunk; :68-71 check '@@' before '+', but a diff
    line '+@@ ...' starts with '+', so it is an added line."""
    diff = D.unified('x\n', 'x\n@@ y\n', 'f')
    assert D.stat('x\n', 'x\n@@ y\n') == (1, 0)
    coloured = D.colorize(diff)
    added = [ln for ln in coloured if '@@ y' in ln][0]
    assert added.startswith(D._c.C_OK)
    assert D._c.C_ACCENT not in added


def test_multi_file_diff_resets_header_state_after_diff_line():
    """diffview.py:46-47: a 'diff ' line ends the hunk, so the next file's '--- '/'+++ ' are headers
    (dim) again, and a '+--- ' content line inside the second hunk is still an added line (:70-71)."""
    diff = [
        'diff x',
        '--- a',
        '+++ b',
        '@@ -1 +1 @@',
        '-x',
        '+y',
        'diff x2',
        '--- c',
        '+++ d',
        '@@ -1 +1 @@',
        '+--- e',
    ]
    out = D.colorize(diff)
    assert out[1].startswith(D._c.C_DIM) and out[2].startswith(D._c.C_DIM)
    assert out[7].startswith(D._c.C_DIM) and out[8].startswith(D._c.C_DIM)
    assert out[10].startswith(D._c.C_OK) and '+--- e' in out[10]


def test_escape_sequences_in_diff_text_are_counted_and_kept_verbatim():
    """diffview.py:51-60 counts an ESC-prefixed line as one added line; :70-73 wrap it without stripping.
    Characterization only: nothing in the module promises sanitizing, so this pins the current pass-through."""
    old = 'a\n'
    new = '\x1b[31mred\x1b[0m\n'
    assert D.stat(old, new) == (1, 1)
    out = D.colorize(D.unified(old, new, 'f'))
    assert any('\x1b[31mred\x1b[0m' in ln and ln.startswith(D._c.C_OK) for ln in out)


def test_nul_lines_in_diff_are_text_with_no_binary_marker():
    """diffview.py:34-36 has no binary branch: NUL lines are diffed as text and no 'Binary files' line is made."""
    lines = D.unified('a\x00\n', 'b\x00\n', 'f')
    assert D.stat('a\x00\n', 'b\x00\n') == (1, 1)
    assert not any('Binary' in ln for ln in lines)


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/diffview.py:85 vs :34-36 (trailing-newline-only change shows +0 -0 and an empty body)')
def test_show_with_a_trailing_newline_only_change_says_no_changes(fake_ui):
    """diffview.py:85 compares raw text, so 'a' -> 'a\\n' is not '(no changes)'; :34-36 splitlines() gives the
    same lines both sides, so stat is (0, 0) and the body is empty. The user sees '+0 -0' and nothing else.
    DEFECT: claude_sessions/diffview.py:85 vs :34-36. Premise: a change the header reports as no lines must
    not be shown as an empty diff."""
    D.show('a', 'a\n', 'CLAUDE.md')
    assert 'no changes' in ''.join(fake_ui.pages[-1]).lower()


def test_show_with_identical_text_says_no_changes(fake_ui):
    """diffview.py:85-88 raw-equal branch."""
    D.show('same\n', 'same\n', 'system prompt')
    assert any('no changes' in ln.lower() for ln in fake_ui.pages[-1])


def test_confirm_whitespace_only_old_is_treated_as_new_content(fake_ui):
    """diffview.py:102 has_old is False for whitespace-only old text, so the full proposed text is shown
    with the 'nothing to compare' header (:119)."""
    fake_ui.events.append(('esc',))
    assert D.confirm('  \n', 'x\n', 'T') is False
    assert any('nothing to compare' in ln for ln in fake_ui.frames[0])


def test_confirm_with_zero_height_still_pages_four_rows(fake_ui):
    """diffview.py:112 page = max(4, frame_height - 7): frame_height 0 gives 4 rows. Two spaces move
    two pages; the clamp at :113 stops at the last four lines."""
    body = ''.join(f'L{i}\n' for i in range(10))
    fake_ui.events.extend([('char', ' '), ('char', ' '), ('enter',)])
    assert D.confirm('', body, 'T') is True
    assert len(fake_ui.frames) == 3
    last = '\n'.join(fake_ui.frames[-1])
    assert 'L6' in last and 'L9' in last and 'L5' not in last
    assert '(end)' in last


def test_confirm_one_column_wide_does_not_raise(fake_ui, monkeypatch):
    """diffview.py:122 pads each row with render.fit to content_width(); a one-column terminal with
    double-width text must render without an exception."""
    monkeypatch.setattr(render, 'content_width', lambda: 1)
    fake_ui.events.append(('enter',))
    assert D.confirm('', '漢字\n', 'T') is True
    assert fake_ui.frames


def test_read_version_rejects_non_numeric_timestamps(tmp_path):
    """diffview.py:246-249: None, text and NaN are not versions; they read as ''."""
    root = str(tmp_path)
    D.record(root, '', 'claude_md', 'a\n', 'b\n')
    for bad in (None, 'abc', 'nan', ''):
        assert D.read_version(root, '', 'claude_md', bad) == ''


def test_last_change_returns_the_newest_row_for_the_key(tmp_path, ticking_clock):
    """diffview.py:310-316 last_change: returns the newest row for the key, not the first one."""
    root = str(tmp_path)
    D.record(root, '', 'claude_md', 'a\n', 'b\n')
    D.record(root, '', 'system_prompt', 'x\n', 'y\n')
    D.record(root, '', 'claude_md', 'b\n', 'c\n')
    assert D.last_change(root, '', 'claude_md')['added'] == 1
    assert D.last_change(root, '', 'system_prompt')['key'] == 'system_prompt'


def test_versions_hides_a_version_whose_file_is_gone(tmp_path, ticking_clock):
    """diffview.py:228-241: a version with no file is not offered (its docstring)."""
    root = str(tmp_path)
    D.record(root, '', 'claude_md', 'a\n', 'b\n')
    D.record(root, '', 'claude_md', 'b\n', 'c\n')
    vs = D.versions(root, '', 'claude_md')
    assert len(vs) == 2
    gone = vs[0]['ts']
    (tmp_path / '.archeus' / 'snapshots' / f'claude_md.{gone}.prev').unlink()
    assert [v['ts'] for v in D.versions(root, '', 'claude_md')] == [vs[1]['ts']]


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/diffview.py:193-194 (two records in one second share <key>.<int ts>.prev; the first version is overwritten)')
def test_two_records_in_one_second_keep_both_versions(tmp_path, frozen_clock):
    """diffview.py:189-194: ts is int(time.time()), so the file name is the same for two records in
    the same second and the second write replaces the first version's content. The index keeps two rows
    (:197-198) but versions() (:228-241) offers one entry with the newer text. Severity is low:
    gaps12 (test_gaps12_diffview_a.py docstring) judged no single caller reaches it, but two separate
    updates or restores inside one second do."""
    root = str(tmp_path)
    D.record(root, '', 'claude_md', 'A\n', 'B\n')
    D.record(root, '', 'claude_md', 'B\n', 'C\n')
    ts = D.versions(root, '', 'claude_md')[0]['ts']
    assert D.read_version(root, '', 'claude_md', ts) == 'A\n'


def test_restore_refuses_an_unknown_key_with_no_target(tmp_path):
    """diffview.py:275-277: a key with no live file returns the 'nothing to restore' message."""
    assert D.restore(str(tmp_path), '', 'system_prompt', 1.0) == (
        False, 'nothing to restore for system_prompt')


def test_restore_to_the_current_content_is_a_noop(tmp_path, ticking_clock):
    """diffview.py:282-283: when the file already holds the stored version, nothing is recorded."""
    root = str(tmp_path)
    D.record(root, '', 'claude_md', 'v1\n', 'v2\n')
    ts = D.versions(root, '', 'claude_md')[0]['ts']
    (tmp_path / 'CLAUDE.md').write_text('v1\n', encoding='utf-8')
    assert D.restore(root, '', 'claude_md', ts) == (True, 'already at that version')
    assert len(D.versions(root, '', 'claude_md')) == 1


def test_restore_snapshots_the_current_text_first(tmp_path, ticking_clock):
    """diffview.py:284 records the live text before the write at :297, so a restore can be undone."""
    root = str(tmp_path)
    D.record(root, '', 'claude_md', 'v1\n', 'v2\n')
    ts = D.versions(root, '', 'claude_md')[0]['ts']
    (tmp_path / 'CLAUDE.md').write_text('live\n', encoding='utf-8')
    ok, msg = D.restore(root, '', 'claude_md', ts)
    assert ok is True and msg == 'restored CLAUDE.md'
    assert (tmp_path / 'CLAUDE.md').read_text(encoding='utf-8') == 'v1\n'
    newest = D.versions(root, '', 'claude_md')[0]['ts']
    assert D.read_version(root, '', 'claude_md', newest) == 'live\n'


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/diffview.py:279 via :253-254 (empty stored version reads as gone)')
def test_restore_of_an_empty_stored_version(tmp_path, ticking_clock):
    """diffview.py:253-254 returns '' both for a gone version and for an empty stored one, and :279 then
    reports 'no longer on disk'. The version file exists (versions() at :228-241 lists it) and an empty
    CLAUDE.md is a real state, so restore must succeed. The fixture is sound: record() with old='' writes
    an empty file (test_gaps12_diffview_a.py:133-138 pins that), and versions() lists it."""
    root = str(tmp_path)
    (tmp_path / 'CLAUDE.md').write_text('x\n', encoding='utf-8')
    D.record(root, '', 'claude_md', '', 'x\n')
    ts = D.versions(root, '', 'claude_md')[0]['ts']
    ok, msg = D.restore(root, '', 'claude_md', ts)
    assert ok is True
    assert (tmp_path / 'CLAUDE.md').read_text(encoding='utf-8') == ''
