"""T-2413 rows 1, 5, 6 and T-2414 F1, F2: scan-lock key, background spawn
cooldown key, progress alias, and the 'L' lessons handlers when a scan is busy.

Every lock lives under tmp_path; process-wide lock state is restored by
monkeypatch. The spawn test runs only on Windows, where the same folder can
be spelled two ways and abspath keeps the spelling.
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest                                      # noqa: E402

from harness import ESC, run_flow                  # noqa: E402
from claude_sessions import lessons, memhub, memory, session_menu   # noqa: E402


@pytest.fixture(autouse=True)
def _isolated_lock_state(monkeypatch):
    monkeypatch.setattr(memory, '_scan_lock_roots', set())
    monkeypatch.setattr(memory, '_scan_lock_root', None)
    monkeypatch.setattr(memory, '_scan_lock_owner', {})
    monkeypatch.setattr(memory, '_bg_spawned', {})
    monkeypatch.setattr(memory, '_pid_alive', lambda pid: True)


def _folder(tmp_path, name):
    p = os.path.join(str(tmp_path), name)
    os.makedirs(p)
    return p


# ── row 1: scan_guard hands the lock the path it was given ──

def test_scan_guard_passes_the_given_path_to_the_lock(monkeypatch, tmp_path):
    path = _folder(tmp_path, 'MixedCase')
    seen = []
    monkeypatch.setattr(memory, 'acquire_scan_lock', lambda p: seen.append(('acquire', p)) or True)
    monkeypatch.setattr(memory, 'clear_scan_lock', lambda p: seen.append(('clear', p)))
    with memory.scan_guard(path):
        pass
    assert seen == [('acquire', path), ('clear', path)]


# ── row 5: the background spawn cooldown is per folder, not per spelling ──

@pytest.mark.skipif(os.name != 'nt', reason='case-variant spellings of one folder are a Windows case')
def test_bg_spawn_cooldown_holds_for_a_case_variant(monkeypatch, tmp_path):
    proj = _folder(tmp_path, 'Proj')
    launched = []
    monkeypatch.setattr(subprocess, 'Popen', lambda *a, **k: launched.append(a) or object())
    assert memory.spawn_background_worker(proj, None) is not None
    assert memory.spawn_background_worker(proj.upper(), None) is None
    assert len(launched) == 1


# ── row 6: a progress line with no path must not land in an arbitrary scan ──

def test_progress_without_path_is_dropped_when_two_scans_are_held(tmp_path):
    a = _folder(tmp_path, 'a')
    b = _folder(tmp_path, 'b')
    assert memory.acquire_scan_lock(a) is True
    assert memory.acquire_scan_lock(b) is True
    memory._report_progress('lessons 1/3')
    assert memory.scan_lock_status(a) == ''
    assert memory.scan_lock_status(b) == ''


# ── T-2414 F1 / F2: a busy scan from the 'L' key is reported, not raised ──

def _busy(*_a, **_k):
    raise memory.MemoryBusy('a memory scan is already running for this project')


def _pending_one(monkeypatch):
    monkeypatch.setattr(lessons, 'pending_sids', lambda *a, **k: ['s1'])
    monkeypatch.setattr(lessons, 'scan_sessions', _busy)
    monkeypatch.setattr(lessons, 'review_screen', lambda *a, **k: None)


def test_memhub_L_with_busy_scan_stays_in_the_hub(monkeypatch, tmp_path):
    _pending_one(monkeypatch)
    proj = _folder(tmp_path, 'proj')
    _ret, _cap, exhausted = run_flow(monkeypatch, [b'L', *ESC], memhub.hub_screen,
                                     proj, str(tmp_path), 'alpha')
    assert exhausted is False


def test_session_menu_L_with_busy_scan_stays_in_the_menu(monkeypatch, tmp_path):
    _pending_one(monkeypatch)
    monkeypatch.setattr(memory, 'spawn_background_worker', lambda *a, **k: None)
    proj = _folder(tmp_path, 'proj')
    rows = [(1.0, 'sid-1', 'hello preview', 0)]
    _ret, _cap, exhausted = run_flow(monkeypatch, [b'L', *ESC], session_menu.sessions_menu,
                                     rows, str(tmp_path), 'alpha', proj)
    assert exhausted is False
