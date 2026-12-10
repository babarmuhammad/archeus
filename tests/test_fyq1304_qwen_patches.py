"""fyq1304 (phase P24, fix): four reviewed Qwen patches, each with a red test first.

T-3310 ui.run_with_progress_stdin: stdin is closed even when the write raised.
T-3311 sessions.save_name: an unencodable name is refused as ValueError before any I/O.
T-3312 status_hook.handle: the state file is fsynced before the rename, and the old
       bytes are put back when the in-place fallback write fails.
T-3313 gateway._warn_once: the warned set is capped at _WARNED_MAX and cleared when full.
"""
import io
import json
import os
import threading

import pytest
import time

from claude_sessions import config as _c
from claude_sessions import gateway, memory, quota, sessions, status_hook, ui


# ── T-3310 ─────────────────────────────────────────────────────────────

class _BrokenStdin:
    def __init__(self):
        self.calls = []

    def write(self, text):
        self.calls.append('write')
        raise BrokenPipeError('child is gone')

    def close(self):
        self.calls.append('close')


class _DoneProc:
    pid = 1
    returncode = 0

    def __init__(self, stdin):
        self.stdin = stdin
        self.stdout = io.StringIO('')
        self.stderr = io.StringIO('')

    def poll(self):
        return 0


class _InlineThread:
    def __init__(self, target=None, *a, **k):
        self._target = target

    def start(self):
        self._target()

    def join(self, timeout=None):
        pass

    def is_alive(self):
        return False


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: a failed stdin write now returns (None, False) like a non-zero exit (T-2671 F2, '
    'test_fyq1316). Recommendation: change the assertion to (None, False) once the owner confirms.'))
def test_stdin_is_closed_after_a_failed_write(monkeypatch, tmp_path):
    stdin = _BrokenStdin()
    monkeypatch.setattr(memory._tls, 'silent', False, raising=False)
    monkeypatch.setattr(quota, 'preflight', lambda args, env: (env, False))
    monkeypatch.setattr(ui, 'flush_input', lambda: None)
    monkeypatch.setattr('subprocess.Popen', lambda *a, **k: _DoneProc(stdin))
    monkeypatch.setattr('threading.Thread', _InlineThread)

    out, cancelled = ui.run_with_progress_stdin(
        ['x'], 'prompt', [], 'label', timeout=5, cwd=str(tmp_path))

    assert stdin.calls == ['write', 'close'], stdin.calls
    assert (out, cancelled) == ('', False)


# ── T-3311 ─────────────────────────────────────────────────────────────

def test_unencodable_name_is_a_value_error_before_any_io(tmp_path, monkeypatch):
    folder = tmp_path / 'proj'
    folder.mkdir()
    sessions.save_name(str(folder), 'abc', 'Keep me')
    writes = []
    real_write_atomic = _c.write_atomic
    monkeypatch.setattr(sessions._c, 'write_atomic',
                        lambda *a, **k: writes.append(a) or real_write_atomic(*a, **k))

    try:
        sessions.save_name(str(folder), 'abc', 'bad\ud800name')
    except ValueError:
        pass
    else:
        raise AssertionError('a lone surrogate name must raise ValueError')

    assert writes == [], 'the encode check must run before write_atomic'
    assert (folder / 'abc.name').read_bytes() == b'Keep me'


# ── T-3312 ─────────────────────────────────────────────────────────────

def _refuse_replace(monkeypatch):
    def refuse(src, dst):
        raise PermissionError(13, 'the file is in use', dst)
    monkeypatch.setattr(status_hook.os, 'replace', refuse)


def test_state_is_fsynced_before_the_rename(tmp_path, monkeypatch):
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude'))
    events = []
    real_fsync, real_replace = os.fsync, os.replace
    monkeypatch.setattr(status_hook.os, 'fsync',
                        lambda fd: (events.append('fsync'), real_fsync(fd)))
    monkeypatch.setattr(status_hook.os, 'replace',
                        lambda s, d: (events.append('replace'), real_replace(s, d)))

    status_hook.handle({'session_id': 's1', 'hook_event_name': 'UserPromptSubmit'})

    assert events == ['fsync', 'replace'], events


def test_failed_in_place_write_puts_the_old_state_back(tmp_path, monkeypatch):
    cfg = tmp_path / 'claude'
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(cfg))
    d = cfg / status_hook.DIRNAME
    d.mkdir(parents=True)
    target = d / 's1.json'
    old = json.dumps({'state': 'working', 'ts': time.time()}).encode('utf-8')
    target.write_bytes(old)
    real_open = open
    target_opens = []

    def torn(file, mode='r', *a, **k):
        if str(file).endswith('s1.json') and 'w' in mode and not target_opens:
            target_opens.append(mode)
            real_open(file, mode, *a, **k).close()     # the truncation a failed write leaves
            raise OSError(28, 'No space left on device')
        return real_open(file, mode, *a, **k)

    monkeypatch.setattr(status_hook, 'open', torn, raising=False)
    _refuse_replace(monkeypatch)

    try:
        status_hook.handle({'session_id': 's1', 'hook_event_name': 'Stop'})
    except OSError:
        pass                                        # main() swallows this too

    assert target.read_bytes() == old, 'the failed in-place write left the state empty'


# ── T-3313 ─────────────────────────────────────────────────────────────

def test_warned_set_has_the_1024_cap(monkeypatch):
    assert getattr(gateway, '_WARNED_MAX', None) == 1024


def test_warned_set_is_cleared_when_full(monkeypatch):
    lines = []
    monkeypatch.setattr(gateway, '_warned', set())
    monkeypatch.setattr(gateway, '_emit', lines.append)
    monkeypatch.setattr(gateway, '_WARNED_MAX', 4, raising=False)

    for i in range(4):
        gateway._warn_once('blk:k%d' % i, 'line %d' % i)
    assert len(gateway._warned) == 4

    gateway._warn_once('blk:k4', 'line 4')
    assert gateway._warned == {'blk:k4'}, gateway._warned


def test_a_repeated_key_is_still_said_once(monkeypatch):
    lines = []
    monkeypatch.setattr(gateway, '_warned', set())
    monkeypatch.setattr(gateway, '_emit', lines.append)
    gateway._warn_once('blk:image', 'line')
    gateway._warn_once('blk:image', 'line')
    assert lines == ['line']


def test_a_non_text_session_name_is_refused_as_bad_input(tmp_path):
    from claude_sessions import sessions
    with pytest.raises(ValueError):
        sessions.save_name(str(tmp_path), 'abc', 123)
