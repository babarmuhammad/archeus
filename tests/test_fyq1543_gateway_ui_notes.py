"""fyq1543 (triage-qwen-T-2748 rows 3b and 7): a truncated data frame is a lost frame,
and run_with_progress carries the open-pipe note like the stdin runner does."""
import io
import subprocess
import threading

import pytest

from claude_sessions import gateway, memory, quota, ui, events


# ── row 3b: an unparseable data frame before [DONE] is a lost frame ──

def test_a_truncated_data_frame_before_done_is_reported_as_lost():
    body = (b'data: {"choices": [{"delta": {"content": "a"}}]}\n'
            b'data: {"choices":\n'
            b'data: [DONE]\n')
    with pytest.raises(ConnectionError, match='lost a frame'):
        list(gateway.iter_sse(io.BytesIO(body)))


# ── row 7: the open-pipe note reaches the failure latch on the run_with_progress path ──

class _Pipe:
    def __init__(self, release=None):
        self._release = release

    def read(self):
        if self._release is not None:
            self._release.wait()     # a grandchild holds the pipe: the read never reaches EOF
        return ''


class _HungProc:
    pid = 1
    returncode = 1

    def __init__(self, release):
        self.stdout = _Pipe(release)
        self.stderr = _Pipe()

    def poll(self):
        return self.returncode


def test_run_with_progress_hung_pipe_records_the_open_pipe_note(monkeypatch):
    release = threading.Event()
    monkeypatch.setattr(subprocess, 'Popen', lambda *a, **k: _HungProc(release))
    monkeypatch.setattr(quota, 'preflight', lambda args, env: (env, False))
    monkeypatch.setattr(quota, 'note_failure', lambda *a: None)
    monkeypatch.setattr(events, 'record', lambda *a, **k: None)
    monkeypatch.setattr(ui, 'flush_input', lambda: None)
    monkeypatch.setattr(ui, 'poll_event', lambda: None)
    monkeypatch.setattr(ui.render, 'render_frame', lambda *a, **k: None)
    monkeypatch.setattr(memory, 'last_call_error', None)
    import claude_sessions.proc as proc_mod
    monkeypatch.setattr(proc_mod, 'terminate_tree', lambda *a, **k: None)
    try:
        assert ui.run_with_progress(['claude', '-p'], [], 'x', timeout=60) == (None, False)
    finally:
        release.set()
    assert 'output still open' in memory.last_call_error


# ── row 7, last-resort path: the note is the reason when nothing else was written ──

def test_the_open_pipe_note_is_the_reason_when_no_output_was_written(monkeypatch):
    monkeypatch.setattr(memory, 'last_call_error', None)
    monkeypatch.setattr(quota, 'note_failure', lambda *a: None)
    monkeypatch.setattr(events, 'record', lambda *a, **k: None)
    ui._note_failure(['claude', '-p'], {}, 1, [ui._OPEN_PIPE], [])
    assert 'output still open' in memory.last_call_error
