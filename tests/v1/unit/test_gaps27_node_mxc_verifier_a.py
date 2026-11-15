"""Edge probes for archeus/node/mxc.py (policy paths, containment, native seam order) and
archeus/node/mxc_verifier.py (the confined child). Every native, Job and process seam is a fake;
nothing here starts a launcher, a process or a container."""

import ntpath
import os
import threading
from types import SimpleNamespace

import pytest

from archeus.node import mxc, mxc_verifier

LEAK = 'ghp_' + 'a' * 36


def _policy(tmp_path, **over):
    ws = tmp_path / 'ws'
    ws.mkdir(exist_ok=True)
    args = dict(workspace=str(ws), cwd=str(ws), command_line='cmd.exe /d /c echo fixture',
                env={'SYSTEMROOT': str(tmp_path / 'sys'), 'LOCALAPPDATA': str(tmp_path / 'local')},
                timeout_ms=1000)
    args.update(over)
    return mxc.compile_policy(**args)


def _windows_paths(monkeypatch):
    monkeypatch.setattr(mxc, 'os', SimpleNamespace(path=ntpath))


@pytest.mark.parametrize('value', [None, '', b'/x', 5, ['/x'], 'rel/x', '.', '..'])
def test_policy_path_refuses_missing_empty_wrong_type_and_relative(value):
    with pytest.raises(mxc.MxcUnavailable):
        mxc._path(value)


def test_policy_path_folds_dot_dot_and_trailing_separator(tmp_path):
    spelled = str(tmp_path / 'a' / '..' / 'b') + os.sep
    assert mxc._path(spelled) == os.path.normpath(str(tmp_path / 'b'))


def test_within_folds_case_and_keeps_siblings_outside_on_windows_paths(monkeypatch):
    _windows_paths(monkeypatch)
    assert mxc._within(r'C:\WS\Sub', r'c:\ws') is True
    assert mxc._within(r'C:\ws', r'C:\ws') is True
    assert mxc._within(r'C:\ws2\x', r'C:\ws') is False
    assert mxc._within(r'D:\ws\x', r'C:\ws') is False


def test_within_treats_a_relative_or_empty_operand_as_outside(tmp_path):
    assert mxc._within('', str(tmp_path)) is False
    assert mxc._within(str(tmp_path), '') is False
    assert mxc._within('relative', str(tmp_path)) is False


def test_scan_grant_refuses_empty_and_relative_roots():
    with pytest.raises(mxc.MxcUnavailable):
        mxc.scan_grant('')
    with pytest.raises(mxc.MxcUnavailable):
        mxc.scan_grant('relative')


@pytest.mark.parametrize('bad', [None, 5, '', [], b'/x'])
def test_compile_refuses_a_workspace_of_the_wrong_shape(tmp_path, bad):
    with pytest.raises(mxc.MxcUnavailable):
        _policy(tmp_path, workspace=bad)


@pytest.mark.parametrize('timeout', [True, False, 0, -1, '5', None, 5.0])
def test_compile_refuses_a_timeout_that_is_not_a_positive_int(tmp_path, timeout):
    with pytest.raises(mxc.MxcUnavailable):
        _policy(tmp_path, timeout_ms=timeout)


@pytest.mark.parametrize('answer', [1, 'yes', None, [True]])
def test_native_schema_answer_must_be_exactly_true(tmp_path, monkeypatch, answer):
    monkeypatch.setattr(mxc, 'NATIVE_RUN_ENABLED', True)
    calls = []

    class Transport:
        def stage_policy(self, raw):
            calls.append('stage')
            return 'policy.json'

        def create_suspended(self, argv, policy):
            calls.append('create')
            raise AssertionError('a policy the schema refused must never reach a launcher')

    backend = mxc.NativeMxc(Transport(), lambda raw: answer)
    with pytest.raises(mxc.MxcUnavailable, match='schema validation failed'):
        backend.spawn(_policy(tmp_path), exe=str(tmp_path / 'launcher.exe'), job=object())
    assert calls == []


def test_job_membership_must_be_exactly_true_and_the_child_is_retained(tmp_path, monkeypatch):
    monkeypatch.setattr(mxc, 'NATIVE_RUN_ENABLED', True)
    events = []

    class Child:
        def terminate(self):
            events.append('terminate')

        def wait(self, timeout):
            events.append('wait')
            return 0

    child = Child()

    class Transport:
        def stage_policy(self, raw):
            return 'policy.json'

        def create_suspended(self, argv, policy):
            return child

        def assign_job(self, job, proc):
            events.append('assign')

        def in_job(self, job, proc):
            return 1

        def resume(self, proc):
            events.append('resume')
            return 1

    backend = mxc.NativeMxc(Transport(), lambda raw: True)
    with pytest.raises(mxc.MxcUnavailable, match='membership unverified') as info:
        backend.spawn(_policy(tmp_path), exe=str(tmp_path / 'launcher.exe'), job=object())
    assert info.value.child is child
    assert events == ['assign', 'terminate', 'wait']


def test_identity_reader_error_propagates_and_yields_no_report(tmp_path):
    fake = mxc.FakeMxc([mxc.FakeOutcome()])
    proc = fake.spawn(_policy(tmp_path), exe='unused', job=object())

    def gone(p):
        raise RuntimeError('reader gone')

    proc.identity_reader = gone
    with pytest.raises(RuntimeError, match='reader gone'):
        mxc.effective_identity(proc)


@pytest.mark.xfail(strict=True, reason="archeus/node/mxc.py:64 _within compares the parent "
                   "unnormalized: a trailing separator on the parent makes a path inside it read "
                   "as outside (isolation._within at isolation.py accepts the same spelling)")
def test_within_accepts_a_parent_spelled_with_a_trailing_separator(tmp_path):
    child = os.path.join(str(tmp_path), 'a')
    assert mxc._within(child, str(tmp_path) + os.sep) is True


@pytest.mark.xfail(strict=True, reason="archeus/node/mxc.py:64 _within('', '') is True: two empty "
                   "operands compare equal under commonpath, so an empty operand reads as "
                   "contained (test_node_mxc_gaps.py pins only one empty operand)")
def test_within_refuses_two_empty_operands():
    assert mxc._within('', '') is False


@pytest.mark.xfail(strict=True, reason="archeus/node/mxc.py:225-227 validate_policy never "
                   "requires the cwd to be canonical (the grant loop at 221-223 does): a lexical "
                   "'..' spelling of an existing directory passes and the launcher gets it raw")
def test_validate_refuses_a_noncanonical_cwd(tmp_path):
    policy = _policy(tmp_path)
    (tmp_path / 'ws' / 'sub').mkdir()
    policy.raw['process']['cwd'] = str(tmp_path / 'ws' / 'sub') + os.sep + '..'
    with pytest.raises(mxc.MxcUnavailable, match='noncanonical'):
        mxc.validate_policy(policy)


class _Process:
    def attach(self, sink, stdin_reader):
        self.sink = sink


class _Launch:
    def __init__(self, wait_error=None):
        self.process = _Process()
        self.stop_reason = None
        self._error = wait_error

    def wait(self, timeout=None, cancelled=None):
        if self._error is not None:
            raise self._error
        return 0

    def cancel(self, reason):
        return reason


@pytest.mark.xfail(strict=True, reason="archeus/node/mxc_verifier.py:34-35 Thread start sits "
                   "outside the try at 28-33: when it raises, the stdin and out handles opened at "
                   "27 and 29 are never closed")
def test_thread_start_failure_closes_both_files(tmp_path, monkeypatch):
    opened = []
    real_open = open

    def recording_open(*args, **kwargs):
        handle = real_open(*args, **kwargs)
        opened.append(handle)
        return handle

    class NoThread:
        def __init__(self, *args, **kwargs):
            pass

        def start(self):
            raise RuntimeError("can't start new thread")

    monkeypatch.setattr(mxc_verifier, 'open', recording_open, raising=False)
    monkeypatch.setattr(mxc_verifier, 'threading',
                        SimpleNamespace(Event=threading.Event, Thread=NoThread))
    stdin = tmp_path / 'stdin.bin'
    stdin.write_bytes(b'')
    with pytest.raises(RuntimeError):
        mxc_verifier.ConfinedChild(_Launch(), 5, str(stdin), str(tmp_path / 'out.log'))
    assert len(opened) == 2
    assert all(handle.closed for handle in opened)


@pytest.mark.xfail(strict=True, reason="archeus/node/mxc_verifier.py:54 the fault keeps the raw "
                   "str(err) of a launcher error, unlike mxc_context.py:59 and "
                   "mxc_watchdog_host.py:90 which keep only the exception type; a token in the "
                   "message reaches ConfinedChild.fault, the reason wait() says it failed for")
def test_launcher_fault_text_does_not_keep_a_secret(tmp_path):
    stdin = tmp_path / 'stdin.bin'
    stdin.write_bytes(b'')
    child = mxc_verifier.ConfinedChild(_Launch(OSError('pipe closed with ' + LEAK)), 5,
                                       str(stdin), str(tmp_path / 'out.log'))
    assert child.wait(5) == 1
    assert LEAK not in child.fault
