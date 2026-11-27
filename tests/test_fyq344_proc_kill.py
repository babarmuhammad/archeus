import subprocess
import threading

from claude_sessions import proc


class _StubbornPopen:
    """A child whose pipes stay open until something sends SIGKILL."""
    pid = 4242
    returncode = None
    stdin = stdout = stderr = None

    def __init__(self, *args, **kwargs):
        self.dead = threading.Event()

    def communicate(self, data=None):
        self.dead.wait(5)
        return ('', '')

    def poll(self):
        return None

    def wait(self, timeout=None):
        if self.dead.wait(timeout):
            return -9
        raise subprocess.TimeoutExpired('sleeper', timeout)


def test_timeout_escalates_to_sigkill_when_sigterm_is_ignored(monkeypatch):
    signals = []
    holder = {}

    def fake_popen(*args, **kwargs):
        holder['p'] = _StubbornPopen()
        return holder['p']

    def fake_kill_group(p, sig=15):
        signals.append(sig)
        if sig == 9:
            p.dead.set()

    monkeypatch.setattr(proc, 'WINDOWS', False)
    monkeypatch.setattr(proc, '_resolve_program', lambda args, cwd: args)
    monkeypatch.setattr(proc, '_cmd_unsafe', lambda args: False)
    monkeypatch.setattr(proc.subprocess, 'Popen', fake_popen)
    monkeypatch.setattr(proc, 'kill_group', fake_kill_group)
    monkeypatch.setattr(proc, '_close_pipes', lambda p: None)

    assert proc.run(['sleeper'], timeout=0.1) is None
    assert signals == [15, 9]
