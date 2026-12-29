import importlib.util
import os
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))


def _load():
    spec = importlib.util.spec_from_file_location(
        'tool_fyq350_drift', os.path.join(ROOT, 'tools', 'claude_tool_drift.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class _Stdin:
    def write(self, data):
        pass

    def close(self):
        pass


class _SlowStderr:
    def __iter__(self):
        time.sleep(0.3)
        yield b'getaddrinfo ENOTFOUND api.invalid\n'

    def close(self):
        pass


class _Lines(list):
    def close(self):
        pass


class FakePopen:
    last = None

    def __init__(self, args, stdin=None, stdout=None, stderr=None, cwd=None, env=None,
                 start_new_session=False):
        self.stdin = _Stdin()
        self.stdout = _Lines()
        self.stderr = _SlowStderr()
        self.env = env
        self.pid = 1
        FakePopen.last = self


def test_stderr_written_just_before_exit_is_still_reported(monkeypatch, capsys, tmp_path):
    mod = _load()
    monkeypatch.setattr(mod.subprocess, 'Popen', FakePopen)
    monkeypatch.setattr(mod.proc, 'kill_tree', lambda p: None)
    assert mod._init('claude', str(tmp_path), [], 1) is None
    assert 'network-looking' in capsys.readouterr().err


def test_child_home_is_the_temp_home_not_the_users(monkeypatch, tmp_path):
    mod = _load()
    monkeypatch.setattr(mod.subprocess, 'Popen', FakePopen)
    monkeypatch.setattr(mod.proc, 'kill_tree', lambda p: None)
    mod._init('claude', str(tmp_path), [], 1)
    assert FakePopen.last.env['HOME'] == str(tmp_path)
    assert FakePopen.last.env['USERPROFILE'] == str(tmp_path)
