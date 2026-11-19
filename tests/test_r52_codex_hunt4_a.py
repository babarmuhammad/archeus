"""Codex hunt 4 probes (csmem, csui): scan-lock reentrancy, lock-file torn reads,
and wall-clock deadlines in the progress runner. Strict xfail: each fails for the
stated reason until the matching source fix lands.

 1. memory.scan_guard       a second thread in the same process treats another
                            thread's live lock as its own reentrancy and runs the
                            refresh body concurrently (strict xfail)
 2. memory._report_progress a reader that lands between the truncate and the JSON
    and _iso write          of a live lock sees garbage, removes the lock and a
                            worker is left unlocked (strict xfail)
 3. memory.acquire_scan_lock the same reader lands between O_EXCL create and the
                            first JSON write (strict xfail)
 4. ui.run_with_progress_stdin a backward/forward wall-clock step ends the wait on
                            time.time() instead of a monotonic clock (strict xfail)
"""
import os
import sys
import threading

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest                                      # noqa: E402

from claude_sessions import memory                 # noqa: E402
from claude_sessions import ui                     # noqa: E402


@pytest.fixture(autouse=True)
def _isolated_lock_state(monkeypatch):
    monkeypatch.setattr(memory, '_scan_lock_roots', set())
    monkeypatch.setattr(memory, '_scan_lock_root', None)
    monkeypatch.setattr(memory, '_pid_alive', lambda pid: True)


def _proj(tmp_path, name='proj'):
    p = tmp_path / name
    p.mkdir()
    return str(p)


def _lock_file(proj):
    return os.path.join(proj, memory.MEM_SUBDIR, memory.SCAN_LOCK)


@pytest.mark.xfail(strict=True, reason='scan_guard reentrancy is process-wide: '
                   'a second thread joins another thread\'s live lock')
def test_scan_guard_second_thread_does_not_run_concurrently(monkeypatch, tmp_path):
    proj = _proj(tmp_path)
    entered = threading.Event()
    release = threading.Event()
    state = {'active': 0, 'max': 0}
    lock = threading.Lock()

    def fake_refresh_locked(project_path, *a, **k):
        with lock:
            state['active'] += 1
            state['max'] = max(state['max'], state['active'])
        if not entered.is_set():
            entered.set()
            release.wait(timeout=5)
        with lock:
            state['active'] -= 1
        return {}

    monkeypatch.setattr(memory, '_refresh_locked', fake_refresh_locked)

    t1 = threading.Thread(target=memory.refresh_memory, args=(proj, None, 'p'))
    t1.start()
    try:
        assert entered.wait(timeout=5)
        try:
            memory.refresh_memory(proj, None, 'p')
        except memory.MemoryBusy:
            pass
    finally:
        release.set()
        t1.join(timeout=10)

    assert state['max'] == 1


@pytest.mark.xfail(strict=True, reason='_report_progress truncates the live lock in '
                   'place; a reader in that window removes it as stale')
def test_reader_inside_progress_write_keeps_live_lock(monkeypatch, tmp_path):
    proj = _proj(tmp_path)
    assert memory.acquire_scan_lock(proj) is True
    seen = {}
    real_iso = memory._iso

    def reader_in_window():
        if 'value' not in seen:
            seen['value'] = memory._read_scan_lock(proj)
        return real_iso()

    monkeypatch.setattr(memory, '_iso', reader_in_window)
    memory._report_progress('memory 1/3', proj)

    assert seen['value'] is not None
    assert os.path.isfile(_lock_file(proj))
    memory.clear_scan_lock(proj)


@pytest.mark.xfail(strict=True, reason='acquire_scan_lock creates the lock empty with '
                   'O_EXCL and fills it later; a reader in that window finds a lock '
                   'file it cannot parse and reports no live worker')
def test_reader_never_sees_empty_lock_file(monkeypatch, tmp_path):
    proj = _proj(tmp_path)
    seen = {}
    real_iso = memory._iso

    def reader_in_window():
        if 'partial' not in seen:
            existed = os.path.exists(_lock_file(proj))
            seen['partial'] = existed and memory._read_scan_lock(proj) is None
        return real_iso()

    monkeypatch.setattr(memory, '_iso', reader_in_window)
    assert memory.acquire_scan_lock(proj) is True

    assert seen['partial'] is False
    memory.clear_scan_lock(proj)


class _FakeStream:
    def __init__(self, text=''):
        self._text = text

    def write(self, s):
        return len(s)

    def close(self):
        pass

    def read(self):
        return self._text


class _FakeProc:
    returncode = 0

    def __init__(self, polls_before_exit=3):
        self._left = polls_before_exit
        self.stdin = _FakeStream()
        self.stdout = _FakeStream('OUT')
        self.stderr = _FakeStream('')
        self.killed = False

    def poll(self):
        if self._left > 0:
            self._left -= 1
            return None
        return 0

    def kill(self):
        self.killed = True


class _Clock:
    """time.time() steps an hour forward after the first read; monotonic is steady."""

    def __init__(self):
        self._wall_calls = 0
        self._mono = 1000.0

    def time(self):
        self._wall_calls += 1
        return 1_700_000_000.0 + (0 if self._wall_calls == 1 else 3600.0)

    def monotonic(self):
        return self._mono

    def sleep(self, s):
        self._mono += s


@pytest.mark.xfail(strict=True, reason='progress runner measures its timeout with '
                   'time.time(); a one-hour wall-clock step kills valid work')
def test_progress_runner_survives_wall_clock_step(monkeypatch):
    from claude_sessions import quota, memory as _mem
    fake = _FakeProc()
    clock = _Clock()
    monkeypatch.setattr(ui, 'time', clock)
    monkeypatch.setattr(ui.render, 'render_frame', lambda *a, **k: None)
    monkeypatch.setattr(ui, 'poll_event', lambda: None)
    monkeypatch.setattr(ui, 'flush_input', lambda: None)
    monkeypatch.setattr(quota, 'preflight', lambda args, env=None: (env, None))
    monkeypatch.setattr(_mem._tls, 'silent', False, raising=False)
    import subprocess
    monkeypatch.setattr(subprocess, 'Popen', lambda *a, **k: fake)

    out, cancelled = ui.run_with_progress_stdin(['claude'], 'prompt', ('a',), 'l',
                                                timeout=240)

    assert not fake.killed
    assert out == 'OUT'
