"""Codex delta24 findings, one section each, built on fyq390, fyq393 and fyq394. Fakes only:
no CLI is started, no pipe is opened for real and no AppContainer is touched.
"""

import importlib.util
import io
import os
import stat
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from claude_sessions import diskgc  # noqa: E402
from v1.unit.test_mxc_native_gaps import launched  # noqa: E402


@pytest.fixture(scope='module')
def drift():
    spec = importlib.util.spec_from_file_location('drift_fyq397', ROOT / 'tools' / 'claude_tool_drift.py')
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


class HeldPipe:
    """A stderr that a descendant keeps open: iteration and close both wait for *release*."""

    def __init__(self, release):
        self.release = release
        self.closed = False

    def __iter__(self):
        self.release.wait()
        return iter([])

    def close(self):
        self.release.wait()
        self.closed = True


INIT = b'{"type":"system","subtype":"init","tools":[]}\n'


# ── claude_tool_drift: a stderr held by a descendant after the CLI exited (delta24 #1) ──

def test_a_descendant_holding_stderr_is_killed_so_the_refusal_is_not_hung(drift, monkeypatch):
    release = threading.Event()
    stdout, stderr = Pipe([INIT]), HeldPipe(release)
    fake = SimpleNamespace(pid=4321, stdin=io.BytesIO(), stdout=stdout, stderr=stderr)
    monkeypatch.setattr(drift.subprocess, 'Popen', lambda *a, **kw: fake)
    monkeypatch.setattr(drift.proc, 'kill_tree', lambda p: None)
    killed = []

    def terminate(p, group=None):
        killed.append((p.pid, group))
        release.set()

    monkeypatch.setattr(drift.proc, 'terminate_tree', terminate)
    result = {}
    worker = threading.Thread(target=lambda: result.update(init=drift._init('claude', 'home', [], 1)),
                              daemon=True)
    worker.start()
    worker.join(15)
    try:
        assert not worker.is_alive()
        assert killed == [(4321, 4321)]
        assert result['init'] == {'type': 'system', 'subtype': 'init', 'tools': []}
    finally:
        release.set()


def test_a_stderr_that_stays_open_is_refused_without_waiting_on_its_close(drift, monkeypatch):
    release = threading.Event()
    stdout, stderr = Pipe([INIT]), HeldPipe(release)
    fake = SimpleNamespace(pid=4321, stdin=io.BytesIO(), stdout=stdout, stderr=stderr)
    monkeypatch.setattr(drift.subprocess, 'Popen', lambda *a, **kw: fake)
    monkeypatch.setattr(drift.proc, 'kill_tree', lambda p: None)
    monkeypatch.setattr(drift.proc, 'terminate_tree', lambda p, group=None: None)
    refusals, result = [], {}
    worker = threading.Thread(
        target=lambda: result.update(init=drift._init('claude', 'home', [], 1, refusals)),
        daemon=True)
    worker.start()
    worker.join(15)
    try:
        assert not worker.is_alive()
        assert result['init'] is None
        assert 'stderr' in refusals[0]
    finally:
        release.set()


# ── mxc_native: queued output is drained before the pipes are abandoned (delta24 #2) ──

def test_queued_output_is_drained_when_the_sink_is_slow_after_the_exit():
    api, child = launched(exit=17, reads={1: [b'aa', b'bb', b'cc', b''], 2: [b'']})
    got = []

    def slow_sink(name, data):
        got.append((name, data))
        api.now += 0.5

    child.attach(sink=slow_sink)
    assert child.wait(timeout=5) == 17
    assert b''.join(data for name, data in got if name == 'stdout') == b'aabbcc'


def test_pipes_abandoned_before_eof_are_reported_as_incomplete():
    api, child = launched(exit=17, reads={1: [], 2: []})
    assert child.wait(timeout=5) == 17
    assert child.incomplete == ('stdout', 'stderr')


def test_pipes_read_to_eof_report_no_incomplete_output():
    api, child = launched(exit=17, reads={1: [b''], 2: [b'']})
    assert child.wait(timeout=5) == 17
    assert child.incomplete == ()


# ── diskgc: the read-only retry is Windows-only and keeps the original mode (delta24 #3) ──

@pytest.fixture
def account(tmp_path):
    acct = tmp_path / 'acct'
    acct.mkdir()
    f = acct / 'old.jsonl'
    f.write_text('x', encoding='utf-8')
    return acct, f


def _remove_as(os_name, path, acct):
    """_remove with os.name set to *os_name*; restored before any assertion can fail."""
    real = os.name
    os.name = os_name
    try:
        return diskgc._remove(path, acct)
    finally:
        os.name = real


def _refuse(err):
    def fail(path):
        raise err
    return fail


def test_a_failed_delete_on_posix_never_changes_the_mode(account, monkeypatch):
    acct, f = account
    chmods = []
    monkeypatch.setattr(os, 'remove', _refuse(PermissionError(13, 'Permission denied')))
    monkeypatch.setattr(os, 'chmod', lambda p, m, *a: chmods.append(m))
    assert _remove_as('posix', str(f), str(acct)) is False
    assert chmods == []


def test_a_non_permission_error_on_windows_is_not_retried_with_a_chmod(account, monkeypatch):
    acct, f = account
    chmods = []
    monkeypatch.setattr(os, 'remove', _refuse(FileNotFoundError(2, 'gone')))
    monkeypatch.setattr(os, 'chmod', lambda p, m, *a: chmods.append(m))
    assert _remove_as('nt', str(f), str(acct)) is False
    assert chmods == []


def test_a_retry_that_still_fails_restores_the_original_mode(account, monkeypatch):
    acct, f = account
    mode = stat.S_IMODE(os.stat(f).st_mode)
    chmods = []
    monkeypatch.setattr(os, 'remove', _refuse(PermissionError(13, 'Permission denied')))
    monkeypatch.setattr(os, 'chmod', lambda p, m, *a: chmods.append(m))
    assert _remove_as('nt', str(f), str(acct)) is False
    assert chmods == [stat.S_IWRITE, mode]
