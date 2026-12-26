"""T-1691 — gap tests for `claude_sessions/session_menu.py` at worktree branch pv20-fxe8.

Existing coverage: test_gaps16_session_menu_a.py (helper moves/deletes, _sid_of basics,
palette and key groups) and test_tui_sessions.py (main loop flows). Probes here are the
branches neither file pins:
 1. :154-170  _delete_session with nothing on disk returns no errors and touches nothing
 2. :147-148  _sid_of keeps the sid when the display name itself contains '::'
 3. :405,522  Back row of an empty archived view: ENTER does not return a value
 4. :623,551,562  'd' on a project with no sessions opens no menu
 5. :595-598  Archive menu Cancel leaves the session live and unmoved
 6. :602-604  a failed archive move flashes the error and keeps the row
 7. :611-616  a delete whose transcript survives keeps the row (the loop's own check)
 8. :524-526  ENTER on an archived session flashes the restore hint and stays in the menu

Every path is under tmp_path (harness Sandbox repoints config, home and temp roots);
keys come from the scripted TuiScript, never a real terminal.
"""
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import Sandbox, run_flow, typed, DOWN, ENTER, ESC, RIGHT  # noqa: E402

from claude_sessions import session_menu                                       # noqa: E402
from claude_sessions import store                                              # noqa: E402
from claude_sessions.session_menu import sessions_menu, _delete_session, _sid_of  # noqa: E402
from claude_sessions.sessions import scan_sessions                             # noqa: E402


def flat(*parts):
    out = []
    for p in parts:
        out.extend(p)
    return out


def open_menu(monkeypatch, sb, keys, folder, name='proj'):
    sess = scan_sessions(folder)
    ret, cap, exhausted = run_flow(
        monkeypatch, keys, sessions_menu,
        sess, folder, name, str(sb.root / 'work' / name))
    result, _foreign_dir = ret if ret is not None else (None, None)
    return result, cap, exhausted


def live_jsonl(folder):
    return [f for f in os.listdir(folder) if f.endswith('.jsonl')]


def test_delete_session_with_nothing_on_disk_reports_no_errors(tmp_path):
    folder = tmp_path / 'proj'
    folder.mkdir()
    assert _delete_session(str(folder), 'nosuchsid') == []
    assert os.listdir(folder) == []


def test_sid_of_keeps_sid_when_the_display_name_contains_the_separator():
    assert _sid_of('resume-named::abc::my::name') == 'abc'
    assert _sid_of('resume-named::abc::') == 'abc'


def test_enter_on_back_row_of_empty_archive_does_not_resume(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    _, _enc, folder, _sids = sb.add_project(n_sessions=0)
    keys = flat(typed('A'), ENTER, ESC)
    result, _cap, _ = open_menu(monkeypatch, sb, keys, folder)
    assert result is None


def test_delete_on_project_without_sessions_opens_no_menu(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    _, _enc, folder, _sids = sb.add_project(n_sessions=0)
    result, cap, _ = open_menu(monkeypatch, sb, flat(typed('d'), ESC), folder)
    assert result is None
    assert 'Archive  (move to archived' not in cap.plain


def test_archive_menu_cancel_leaves_the_session_live(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    _, _enc, folder, _sids = sb.add_project(n_sessions=1)
    keys = flat(DOWN, DOWN, typed('d'), DOWN, DOWN, ENTER, ESC)
    open_menu(monkeypatch, sb, keys, folder)
    assert len(live_jsonl(folder)) == 1
    arch = os.path.join(folder, 'archived')
    assert not os.path.isdir(arch) or not [f for f in os.listdir(arch) if f.endswith('.jsonl')]


def test_failed_archive_move_flashes_error_and_keeps_the_row(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    _, _enc, folder, _sids = sb.add_project(n_sessions=1)

    def refuse(src, dst):
        raise OSError('move refused by test')

    monkeypatch.setattr(session_menu.shutil, 'move', refuse)
    keys = flat(DOWN, DOWN, typed('d'), ENTER, ESC)
    _result, cap, _ = open_menu(monkeypatch, sb, keys, folder)
    assert len(live_jsonl(folder)) == 1
    assert 'Archive failed' in cap.plain


def test_delete_whose_transcript_survives_keeps_the_row(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    _, _enc, folder, sids = sb.add_project(n_sessions=1)
    transcript = store.transcript_path(folder, sids[0])
    real_remove = os.remove

    def refuse_jsonl(p, *a, **k):
        if str(p).endswith('.jsonl'):
            raise PermissionError('locked by test')
        return real_remove(p, *a, **k)

    monkeypatch.setattr(session_menu.os, 'remove', refuse_jsonl)
    keys = flat(DOWN, DOWN, typed('d'), DOWN, ENTER, RIGHT, ENTER, ESC)
    _result, cap, _ = open_menu(monkeypatch, sb, keys, folder)
    assert os.path.exists(transcript)
    assert 'Delete failed' in cap.plain


def test_enter_on_archived_session_flashes_and_stays_in_menu(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    _, _enc, folder, sids = sb.add_project(n_sessions=1)
    arch = os.path.join(folder, 'archived')
    os.makedirs(arch)
    shutil.move(store.transcript_path(folder, sids[0]), store.transcript_path(arch, sids[0]))
    keys = flat(typed('A'), ENTER, ESC, ESC)
    result, cap, exhausted = open_menu(monkeypatch, sb, keys, folder)
    assert result is None
    assert not exhausted
    assert 'press d to restore first' in cap.plain
