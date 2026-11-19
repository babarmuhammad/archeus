"""T-2225 Qwen transcript/render/session_menu/ui review, findings F7-F11.

Strict xfail probes: each states the behaviour a fix must produce and fails
today for the reason in its marker. A probe that starts passing is a fixed
defect and the marker must come off. Nothing here reads a real transcript,
settings file or account home; sessions live in tmp_path and terminal input
is scripted.
"""

import os
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import diffview, harnesses, render, session_menu, stats, store, transcript, ui  # noqa: E402


def _frames(monkeypatch):
    frames = []
    monkeypatch.setattr(render, 'render_frame', lambda frame: frames.append(list(frame)))
    monkeypatch.setattr(ui, 'flush_input', lambda: None)
    return frames


def _scripted(monkeypatch, events):
    feed = iter(events)
    monkeypatch.setattr(ui, 'wait_event', lambda: next(feed))


# ── F7: harness rates ──────────────────────────────────────────

@pytest.mark.xfail(strict=True, reason='F7: _harness_rates tests `if _HARNESS_RATES:`, so an empty '
                   'catalogue is never remembered and the disk walk runs again on every call')
def test_f7_an_empty_harness_catalogue_is_read_once(monkeypatch):
    calls = []

    def impl(kind, hid):
        def rows(home):
            calls.append(hid)
            return []
        return rows

    monkeypatch.setattr(harnesses, 'ids', lambda: ['pi'])
    monkeypatch.setattr(harnesses, 'descriptor', lambda hid: {'catalogue': True})
    monkeypatch.setattr(harnesses, 'home_dir', lambda hid: 'fake-home')
    monkeypatch.setattr(harnesses, 'impl', impl)
    stats._harness_rates()
    stats._harness_rates()
    assert calls == ['pi']


@pytest.mark.xfail(strict=True, raises=AttributeError, reason='F7: a non-dict row in another program\'s '
                   'catalogue escapes the try, so r.get raises out of _harness_rates')
def test_f7_a_malformed_catalogue_row_is_skipped_not_raised(monkeypatch):
    rows = ['junk', {'cost': {'input': 1, 'output': 2}},
            {'id': 'p/ok', 'cost': {'input': 1, 'output': 2}}]
    monkeypatch.setattr(harnesses, 'ids', lambda: ['pi'])
    monkeypatch.setattr(harnesses, 'descriptor', lambda hid: {'catalogue': True})
    monkeypatch.setattr(harnesses, 'home_dir', lambda hid: 'fake-home')
    monkeypatch.setattr(harnesses, 'impl', lambda kind, hid: (lambda home: rows))
    got = stats._harness_rates()
    assert got.get('p/ok') == {'in': 1.0, 'out': 2.0}


# ── F8: typed text echoed without clean() ──────────────────────

@pytest.mark.xfail(strict=True, reason='F8: render.hint_keys cleans key and label but echoes prefix '
                   'and suffix raw, so an escape in a pager query reaches the terminal')
def test_f8_hint_keys_prefix_cannot_carry_an_escape(monkeypatch):
    out = render.hint_keys([('ENTER', 'go')], prefix='\x1b[2J')
    assert '\x1b[2J' not in out


@pytest.mark.xfail(strict=True, reason='F8: text_input echoes its buffer raw (ui.py text_input frame), '
                   'so a C1 character typed or pasted is written to the screen')
def test_f8_text_input_echo_drops_control_characters(monkeypatch):
    frames = _frames(monkeypatch)
    _scripted(monkeypatch, [('char', '\x9b'), ('enter', None)])
    ui.text_input('Name:')
    shown = [ln for frame in frames for ln in frame]
    assert not any('\x9b' in ln for ln in shown)


# ── F9: diffview.confirm writes proposed bytes raw ─────────────

@pytest.mark.xfail(strict=True, reason='F9: diffview.confirm fits the proposed lines without sgr_safe, '
                   'so an escape in the file content is written to the approval screen')
def test_f9_confirm_preview_of_content_is_inert(monkeypatch):
    frames = _frames(monkeypatch)
    _scripted(monkeypatch, [('enter', None)])
    assert diffview.confirm('a\n', 'a\nb \x1b[2J\n', 'CLAUDE.md') is True
    shown = [ln for frame in frames for ln in frame]
    assert not any('\x1b[2J' in ln for ln in shown)


@pytest.mark.xfail(strict=True, reason='F9: confirm builds its header from the title raw, so an escape '
                   'in a title reaches the screen')
def test_f9_confirm_title_is_inert(monkeypatch):
    frames = _frames(monkeypatch)
    _scripted(monkeypatch, [('enter', None)])
    diffview.confirm('a\n', 'b\n', 'T\x1b[2J')
    shown = [ln for frame in frames for ln in frame]
    assert not any('\x1b[2J' in ln for ln in shown)


# ── F10: an unreadable transcript exports as an empty success ──

@pytest.mark.xfail(strict=True, reason='F10: iter_json returns nothing on any OSError, so an unreadable '
                   'transcript exports a header-only file and reports success')
def test_f10_an_unreadable_transcript_is_not_exported_as_empty(monkeypatch, tmp_path):
    proj = tmp_path / 'proj'
    proj.mkdir()
    jsonl = store.transcript_path(str(proj), 'abc123')
    os.makedirs(jsonl)                       # a directory where the transcript should be: open() fails
    monkeypatch.setattr(transcript, 'load_name', lambda *a, **k: '')
    monkeypatch.setattr(transcript, 'open_in_editor', lambda p: None)
    monkeypatch.setattr('claude_sessions.stats.get_session_stats_cached', lambda p: {})
    ok, msg = transcript.export_transcript(str(proj), 'abc123', str(proj))
    assert ok is False, msg
    assert not [f for f in os.listdir(proj) if f.endswith('.md')]


# ── F11: delete and archive ordering ───────────────────────────

def _sid_files(folder, sid):
    os.makedirs(folder, exist_ok=True)
    (folder / f'{sid}.jsonl').write_text('{}\n', encoding='utf-8')
    (folder / f'{sid}.name').write_text('name', encoding='utf-8')


@pytest.mark.xfail(strict=True, reason='F11: _delete_session removes the .name and .jsonl before its '
                   'containment check on the sidecar directory, so a refusal still loses the transcript')
def test_f11_delete_refusal_leaves_the_transcript_in_place(tmp_path):
    live = tmp_path / 'live'
    outside = tmp_path / 'outside'
    outside.mkdir()
    (outside / 'keep.txt').write_text('keep', encoding='utf-8')
    _sid_files(live, 'abc123')
    link = str(live / 'abc123')
    try:
        os.symlink(str(outside), link, target_is_directory=True)
    except OSError:
        subprocess.run(['cmd', '/c', 'mklink', '/J', link, str(outside)], check=True,
                       capture_output=True)
    errors = session_menu._delete_session(str(live), 'abc123')
    assert errors
    assert (live / 'abc123.jsonl').exists()


@pytest.mark.xfail(strict=True, reason='F11: _move_session moves the .name file and the sidecar before the '
                   'transcript, so a failed transcript move splits the session across two folders')
def test_f11_failed_transcript_move_leaves_the_session_whole(monkeypatch, tmp_path):
    live, arch = tmp_path / 'live', tmp_path / 'arch'
    _sid_files(live, 'abc123')
    (live / 'abc123').mkdir()
    (live / 'abc123' / 'side.txt').write_text('x', encoding='utf-8')
    real_move = session_menu.shutil.move

    def failing(src, dst, *a, **k):
        if str(src).endswith('.jsonl'):
            raise PermissionError('transcript held open')
        return real_move(src, dst, *a, **k)

    monkeypatch.setattr(session_menu.shutil, 'move', failing)
    session_menu._move_session(str(live), str(arch), 'abc123')
    assert (live / 'abc123.name').exists()
    assert (live / 'abc123').is_dir()


@pytest.mark.xfail(strict=True, reason='F11: when the archive already holds the sidecar directory, '
                   'shutil.move nests it as archived/sid/sid instead of refusing or merging')
def test_f11_archiving_over_an_existing_sidecar_does_not_nest_it(tmp_path):
    live, arch = tmp_path / 'live', tmp_path / 'arch'
    _sid_files(live, 'abc123')
    (live / 'abc123').mkdir()
    (live / 'abc123' / 'side.txt').write_text('x', encoding='utf-8')
    (arch / 'abc123').mkdir(parents=True)
    session_menu._move_session(str(live), str(arch), 'abc123')
    assert not (arch / 'abc123' / 'abc123').exists()
