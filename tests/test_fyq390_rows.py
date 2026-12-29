# Audit rows F5 and F7 of triage r55 T-2319 (tools/claude_tool_drift.py): one red test each.
import importlib.util
import io
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
TOOL = ROOT / 'tools' / 'claude_tool_drift.py'


@pytest.fixture(scope='module')
def drift():
    spec = importlib.util.spec_from_file_location('drift_fyq390', TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Pipe:
    def __init__(self, lines=(), release=None):
        self.lines = list(lines)
        self.release = release
        self.closed = False

    def __iter__(self):
        if self.release is not None:
            self.release.wait(10)
        return iter(self.lines)

    def close(self):
        self.closed = True


def test_child_temp_variables_point_under_the_throwaway_home(drift, monkeypatch):
    real = 'C:\\Users\\someone\\AppData\\Local\\Temp'
    monkeypatch.setattr(drift.os, 'environ', {'PATH': 'C:\\bin', 'TEMP': real, 'TMP': real, 'TMPDIR': real})
    env = drift._env('C:\\sandbox', 1234)
    assert env['TEMP'] == env['TMP'] == env['TMPDIR'] == 'C:\\sandbox'


def test_a_refused_run_reports_its_reason_not_no_init_event(drift, monkeypatch):
    monkeypatch.setattr(drift.config, 'get_claude_exe', lambda: 'claude')
    monkeypatch.setattr(drift.subprocess, 'run', lambda args, **kw: SimpleNamespace(stdout='2.1.0 (Claude Code)\n'))
    reason = 'the CLI stderr did not close, so it cannot be checked: run refused'

    def fake_init(exe, home, extra, port, refusals=None):
        if refusals is not None:
            refusals.append(reason)
        return None

    monkeypatch.setattr(drift, '_init', fake_init)
    assert drift.check('home') == {'version': '2.1.0', 'error': reason}


def test_a_network_refused_run_closes_both_pipes(drift, monkeypatch):
    stdout = Pipe([b'{"subtype":"init","tools":[]}\n'])
    stderr = Pipe([b'getaddrinfo ENOTFOUND api.invalid\n'])
    fake = SimpleNamespace(stdin=io.BytesIO(), stdout=stdout, stderr=stderr)
    monkeypatch.setattr(drift.subprocess, 'Popen', lambda *a, **kw: fake)
    monkeypatch.setattr(drift.proc, 'kill_tree', lambda p: None)
    refusals = []
    assert drift._init('claude', 'home', [], 1, refusals) is None
    assert stdout.closed and stderr.closed
    assert 'ENOTFOUND' in refusals[0]


def test_a_stderr_that_never_closes_names_stderr_in_the_reason(drift, monkeypatch):
    release = threading.Event()
    init = b'{"type":"system","subtype":"init","tools":[]}\n'
    stdout, stderr = Pipe([init]), Pipe(release=release)
    fake = SimpleNamespace(pid=4321, stdin=io.BytesIO(), stdout=stdout, stderr=stderr)
    monkeypatch.setattr(drift.subprocess, 'Popen', lambda *a, **kw: fake)
    monkeypatch.setattr(drift.proc, 'kill_tree', lambda p: None)
    monkeypatch.setattr(drift.proc, 'terminate_tree', lambda p, group=None: None)
    refusals = []
    try:
        assert drift._init('claude', 'home', [], 1, refusals) is None
    finally:
        release.set()
    assert 'stderr' in refusals[0]
    assert stderr.closed
