import importlib
import os
import signal
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
V = importlib.import_module('v1_env')


class _FakeEnv:
    child = None
    info = {'port': 1}

    def __init__(self, *a, **k):
        pass

    def start(self):
        pass

    def wait_healthy(self, timeout=0):
        return True

    def run(self, poll_s=0):
        pass

    def _exited(self):
        pass

    def stop(self, wait_s=0):
        pass


@pytest.mark.skipif(not hasattr(signal, 'SIGBREAK'), reason='SIGBREAK is Windows only')
def test_clean_run_exits_zero_when_sigbreak_has_no_python_handler(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'cc'))
    real_getsignal = signal.getsignal

    def getsignal(sig):
        return None if sig == signal.SIGBREAK else real_getsignal(sig)

    def set_signal(sig, handler):
        if handler is None:
            raise TypeError('signal handler must be signal.SIG_IGN, signal.SIG_DFL, '
                            'or a callable object')

    monkeypatch.setattr(signal, 'getsignal', getsignal)
    monkeypatch.setattr(signal, 'signal', set_signal)
    monkeypatch.setattr(V, 'Env', _FakeEnv)
    monkeypatch.setattr(V, 'spa_problem', lambda: (None, None))
    monkeypatch.setattr(V.discovery, 'discover', lambda: ('not_running', None))
    assert V.main(['--no-browser'], opener=lambda *a: None) == 0


@pytest.mark.skipif(os.name != 'nt', reason='the shortcut is made by Windows PowerShell')
def test_a_desktop_path_with_other_letters_is_read_as_powershell_wrote_it():
    script = V.shortcut_script('remove').replace(
        "[Environment]::GetFolderPath('Desktop')", "'C:\\none\\' + [char]0x0421 + [char]0x0442")
    assert 'GetFolderPath' not in script
    said = []
    def run(argv, **kw):
        r = subprocess.run(argv[:-1] + [script], **kw)
        said.append(r.stdout.strip())
        return r
    assert V.shortcut('remove', run=run) == 0
    assert said[0].startswith('C:\\none\\\u0421\u0442\\')
