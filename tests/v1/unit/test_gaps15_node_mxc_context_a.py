"""T-1514: the uncovered branches of `archeus/node/mxc_context.py` 20-128 (the pump's fail-closed
exits, the stream and handle cleanup, the transport limits, and the launch's refusal), at tip
d90db18a.

Ranked, each name is the branch its assertion catches:

  1 `_pump` 50-55                 a missing prompt faults the pump, cancels with its exception name
                                  and reads as exit 1
  2 `_pump` 50-52                 a prompt opened before a failed stream open is closed, exit 1
  3 `_pump` 48, 52, 57            a clean wait gives exit 0, and poll answers only after the end
  4 `_pump` 53, 56-58             a SystemExit (not an Exception) still sets exit 1 and the end
  5 `_write` 41-42                bytes reach the stream file while the launch is still running
  6 `_limits` 89-93               no output bound gives STREAM_BYTES, no total bound gives no key
  7 `_limits` 94-97               a total bound is passed, 1.5 s is 1500 ms, no timeout gives no key
  8 `_limits` 96                  a 0.7 ms timeout truncates to 0 (plain pin, not a defect)
  9 `_limits` 89-90               an empty limits mapping gives only the transport output bound
 10 `launch` 101-104              an establish refusal becomes SpawnFailed and never calls the boundary

Closest existing tests, for comparison only: tests/v1/unit/test_gaps2_node_mxc_context.py (launch
and cancel) and tests/v1/unit/test_gaps_node_mxc.py.

The launch, its process and the authority are fakes. No thread is joined past the pump's own end,
and no subprocess starts.
"""

from types import SimpleNamespace

import pytest

from archeus.harnesses import base
from archeus.node.isolation import IsolationUnavailable
from archeus.node.mxc_context import MxcChild, MxcIsolationContext, STREAM_BYTES


class FakeProcess:
    def attach(self, sink, stdin_reader):
        self.sink, self.stdin_reader = sink, stdin_reader


class FakeLaunch:
    def __init__(self, wait=0, on_wait=None):
        self.pid, self.process = 77, FakeProcess()
        self._wait, self.on_wait, self.cancels = wait, on_wait, []

    def wait(self, cancelled=None):
        if self.on_wait:
            self.on_wait(self)
        if isinstance(self._wait, BaseException):
            raise self._wait
        return self._wait

    def cancel(self, reason='cancelled'):
        self.cancels.append(reason)


def paths(tmp_path, prompt=True, stream_dir=None):
    prompt_path = tmp_path / 'prompt.txt'
    if prompt:
        prompt_path.write_bytes(b'do the thing')
    stream_path = (stream_dir or tmp_path) / 'stream.log'
    return SimpleNamespace(prompt=str(prompt_path), stream=str(stream_path))


def test_a_missing_prompt_faults_the_pump_and_ends_the_launch_with_exit_one(tmp_path):
    launch = FakeLaunch()
    child = MxcChild(launch, paths(tmp_path, prompt=False))
    child.start()
    assert child.wait(5) == 1
    assert isinstance(child.fault, FileNotFoundError)
    assert launch.cancels == ['the pump failed: FileNotFoundError']


def test_a_stream_that_cannot_open_closes_the_prompt_and_exits_one(tmp_path):
    launch = FakeLaunch()
    child = MxcChild(launch, paths(tmp_path, stream_dir=tmp_path / 'missing'))
    child.start()
    assert child.wait(5) == 1
    assert child._in.closed is True
    assert isinstance(child.fault, FileNotFoundError)
    assert launch.cancels == ['the pump failed: FileNotFoundError']


def test_a_clean_wait_exits_zero_and_poll_answers_only_after_the_end(tmp_path):
    child = MxcChild(FakeLaunch(wait=0), paths(tmp_path))
    assert child.poll() is None
    child.start()
    assert child.wait(5) == 0
    assert child.poll() == 0 and child._done.is_set()
    assert child.fault is None


def test_a_system_exit_from_the_wait_still_ends_the_pump_with_exit_one(tmp_path):
    child = MxcChild(FakeLaunch(wait=SystemExit(3)), paths(tmp_path))
    with pytest.raises(SystemExit):
        child._pump()
    assert child._exit == 1
    assert child._done.is_set()
    assert child.fault is None


def test_output_reaches_the_stream_file_while_the_launch_is_still_running(tmp_path):
    stream = paths(tmp_path).stream
    seen = {}

    def on_wait(launch):
        launch.process.sink('stdout', b'hello')
        with open(stream, 'rb') as tail:
            seen['tail'] = tail.read()
    child = MxcChild(FakeLaunch(on_wait=on_wait), paths(tmp_path))
    child.start()
    child.wait(5)
    assert seen['tail'] == b'hello'


def _context(limits):
    ctx = MxcIsolationContext.__new__(MxcIsolationContext)
    ctx.request = SimpleNamespace(limits=limits)
    return ctx


def test_with_no_limits_the_transport_gets_only_the_stream_bound():
    assert _context({})._limits() == {'transport': {'output_limit': STREAM_BYTES}}


def test_a_total_bound_is_passed_and_an_absent_one_is_not_invented():
    assert _context({'total_bytes': 5})._limits() == {
        'transport': {'output_limit': STREAM_BYTES, 'total_limit': 5}}
    assert 'total_limit' not in _context({})._limits()['transport']


def test_a_timeout_in_seconds_becomes_milliseconds_and_an_absent_one_is_not_set():
    assert _context({'timeout_s': 1.5})._limits()['timeout_ms'] == 1500
    assert 'timeout_ms' not in _context({})._limits()


def test_a_sub_millisecond_timeout_truncates_to_zero_as_the_boundary_receives_it():
    assert _context({'timeout_s': 0.0007})._limits()['timeout_ms'] == 0


class Authority:
    def __init__(self):
        self.boundary = SimpleNamespace(launch=self._boundary_launch)
        self.boundary_calls = []

    def _boundary_launch(self, *args, **kwargs):
        self.boundary_calls.append((args, kwargs))

    def establish(self, request, paths):
        raise IsolationUnavailable('profile_gone', 'the name was released')


def test_an_establishment_refusal_becomes_a_spawn_failure_and_never_reaches_the_boundary(
        tmp_path):
    authority = Authority()
    ctx = _context({})
    ctx.authority = authority
    with pytest.raises(base.SpawnFailed) as caught:
        ctx.launch(['tool.exe'], cwd=str(tmp_path), env={}, paths=paths(tmp_path))
    assert str(caught.value) == 'isolation: profile_gone (the name was released)'
    assert authority.boundary_calls == []
