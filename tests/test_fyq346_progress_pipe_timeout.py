import subprocess
import threading

from claude_sessions import quota
from claude_sessions import ui


def test_run_with_progress_reports_no_result_when_stdout_is_still_open(monkeypatch):
    release = threading.Event()

    class _Pipe:
        def __init__(self, blocking):
            self.blocking = blocking

        def read(self):
            if self.blocking:
                release.wait(10)
                return 'partial'
            return ''

    class _Proc:
        returncode = 0
        pid = 999999

        def __init__(self, *a, **k):
            self.stdout = _Pipe(True)
            self.stderr = _Pipe(False)

        def poll(self):
            return 0

        def wait(self, *a, **k):
            return 0

    monkeypatch.setattr(subprocess, 'Popen', _Proc)
    monkeypatch.setattr(ui, 'flush_input', lambda: None)
    monkeypatch.setattr(quota, 'preflight', lambda args, env: (env, False))
    try:
        out, cancelled = ui.run_with_progress(['claude'], ['x'], 'label', timeout=5)
    finally:
        release.set()

    assert out is None
    assert cancelled is False
