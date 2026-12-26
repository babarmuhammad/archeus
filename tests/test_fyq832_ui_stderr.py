import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from claude_sessions import memory, proc, quota, ui


class _Pipe:
    def __init__(self, fn):
        self._fn = fn

    def read(self):
        return self._fn()


class _FakeProc:
    pid = 0
    returncode = None

    def __init__(self, stderr_fn):
        self.stdin = None
        self.stdout = _Pipe(lambda: '')
        self.stderr = _Pipe(stderr_fn)

    def poll(self):
        self.returncode = 0
        return 0


@pytest.mark.parametrize('name', ['run_with_progress', 'run_with_progress_stdin'])
def test_stderr_reader_is_joined_after_terminate(monkeypatch, name):
    """The stderr pipe is still open after the child exits (a grandchild holds it). The
    kill closes it; the reader must finish before the call returns, not be left as a
    daemon thread that is still running."""
    monkeypatch.setattr(memory._tls, 'silent', False, raising=False)
    monkeypatch.setattr(ui, 'flush_input', lambda: None)
    monkeypatch.setattr(quota, 'preflight', lambda args, env: (env, False))
    release = threading.Event()
    done = threading.Event()

    def stderr_read():
        release.wait(30)
        time.sleep(0.2)
        done.set()
        return 'boom'

    import subprocess
    monkeypatch.setattr(subprocess, 'Popen', lambda *a, **k: _FakeProc(stderr_read))
    monkeypatch.setattr(proc, 'terminate_tree', lambda *a, **k: release.set())
    fn = getattr(ui, name)
    args = (['x'], ('A', 'B'), 'label') if name == 'run_with_progress' else (['x'], 'in', ('A', 'B'), 'label')
    out, cancelled = fn(*args)
    assert out is None and cancelled is False
    assert done.is_set(), 'stderr reader still running when the call returned'
