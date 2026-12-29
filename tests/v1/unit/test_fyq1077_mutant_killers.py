"""Killers for the mutants fyq1053 left alive: mxc_native.create_suspended (X01, X02, X04,
X07, X10) and execution manager _tail, _reconcile_one, _adapter (M01, M02, M05, M08, M10,
M11, M12, M13). Fakes only: no process, pipe, policy file or native call."""

from types import SimpleNamespace

import pytest

from archeus.core.application import executions as X
from archeus.core.domain import ids
from archeus.core.execution import manager as M
from archeus.harnesses import base
from archeus.harnesses.registry import PolicyStubError
from archeus.node import mxc, mxc_native as native

APP = 'C:\\Archeus\\launcher.exe'
POLICY_PATH = 'C:\\Archeus\\policy.json'


class FakeWin32:
    def __init__(self, *, delete_fails=False):
        self.calls, self.pipes, self.removed, self.deleted = [], [], [], []
        self.closed, self.terminated = [], []
        self.handle_seq = 100
        self.delete_fails = delete_fails

    def _handle(self):
        self.handle_seq += 1
        return self.handle_seq

    def protected_policy(self, data):
        return POLICY_PATH, self._handle()

    def remove_policy(self, path, handle):
        self.removed.append((path, handle))

    def pipe(self, *, parent_reads):
        parent, inherited = self._handle(), self._handle()
        self.pipes.append((parent, inherited))
        return parent, inherited

    def attribute_list(self, handles):
        return ('attributes', tuple(handles))

    def delete_attribute_list(self, attributes):
        self.deleted.append(attributes)
        if self.delete_fails:
            raise RuntimeError('attribute list release failed')

    def create_process_w(self, **kw):
        return 'proc', 'thread', 4321

    def creation_time(self, process):
        return 2222

    def close_handle(self, handle):
        self.closed.append(handle)

    def terminate_process(self, process):
        self.terminated.append(process)


def _staged(api):
    transport = native.Transport(api, SimpleNamespace(assign_job=lambda *a: None))
    policy = SimpleNamespace(raw={'process': {'cwd': 'C:\\Archeus\\work', 'timeout': 5000}})
    path = transport.stage_policy(policy.raw)
    return transport, policy, path


def test_a_failed_attribute_release_terminates_the_suspended_child():
    api = FakeWin32(delete_fails=True)
    transport, policy, path = _staged(api)
    with pytest.raises(RuntimeError):
        transport.create_suspended([APP, path], policy=policy, policy_path=path)
    assert api.terminated == ['proc']


def test_a_failed_attribute_release_closes_each_handle_once():
    api = FakeWin32(delete_fails=True)
    transport, policy, path = _staged(api)
    with pytest.raises(RuntimeError):
        transport.create_suspended([APP, path], policy=policy, policy_path=path)
    assert len(api.closed) == len(set(api.closed))


def test_a_successful_launch_leaves_the_policy_to_the_child_that_releases_it():
    api = FakeWin32()
    transport, policy, path = _staged(api)
    transport.create_suspended([APP, path], policy=policy, policy_path=path)
    assert api.removed == []


def test_a_rooted_application_without_a_drive_is_refused_before_any_pipe():
    api = FakeWin32()
    transport, policy, path = _staged(api)
    with pytest.raises(mxc.MxcUnavailable):
        transport.create_suspended(['\\launcher.exe', path], policy=policy, policy_path=path)
    assert api.pipes == []


def test_the_child_takes_the_policy_timeout_in_seconds():
    api = FakeWin32()
    transport, policy, path = _staged(api)
    child = transport.create_suspended([APP, path], policy=policy, policy_path=path)
    assert child.timeout == 5


class _Node:
    def __init__(self, *, alive=False, files=(None, None, False), kills=True):
        self._alive, self._files, self._kills = alive, files, kills
        self.identity_kills = []

    def _registry(self, line):
        pass

    def files(self, execution_id):
        return self._files

    def alive(self, handle):
        return self._alive

    def kill_identity(self, handle):
        self.identity_kills.append(handle)
        return self._kills


def _mgr(node, registry_get):
    m = M.ExecutionManager.__new__(M.ExecutionManager)
    m.node = node
    m._noted, m._unconfirmed_since = set(), {}
    m.calls = []
    m.registry = SimpleNamespace(get=registry_get)
    m._do = lambda command, **kw: m.calls.append((command.__name__, kw)) or {'refused': False}
    m._tombstone = lambda e: None
    return m


def _e(state='RUNNING', process_seq=1):
    return SimpleNamespace(id=ids.new_id('execution'), state=state, mission_id='mission-1',
                           harness_id='fake', process_seq=process_seq, account_id=None)


def _no_harness(harness_id):
    raise KeyError(harness_id)


def _tail_manager():
    m = _mgr(_Node(), lambda hid: None)
    e = _e()
    p = M.ExecutionManager._fresh(SimpleNamespace(), SimpleNamespace(), 1, 0, None)
    p.update(adapter=SimpleNamespace(inspect=lambda handle, off: _raise_os()), handle=None, offset=0)
    m._procs = {e.id: p}
    return m, e, p


def _raise_os():
    raise OSError('stream gone')


def test_an_unreadable_stream_pass_returns_false_and_never_raises():
    m, e, p = _tail_manager()
    assert m._tail(e, p) is False


def test_an_unreadable_stream_pass_reports_no_progress():
    m, e, p = _tail_manager()
    assert m._tail(e, p) is not True


def test_an_unconfirmed_adapter_leaves_the_execution_unreconciled(monkeypatch):
    m = _mgr(_Node(), _no_harness)
    m._adapter = lambda e, handle=None: M.UNCONFIRMED
    assert m._reconcile_one(_e(), False) is False


def test_an_intent_execution_keeps_its_process_handle_whatever_the_sequence(monkeypatch):
    seen = []
    node = _Node(files=(None, {'pid': 4242, 'create_time': 7.5, 'process_seq': 3}, False))
    m = _mgr(node, _no_harness)
    m._adapter = lambda e, handle=None: seen.append(handle) or None
    m._reconcile_one(_e(state='INTENT', process_seq=1), False)
    assert seen and seen[0] is not None


def _handle():
    return base.ProcessHandle('execution-1', 4242, 7.5, 'C:\\Archeus\\exec')


def test_an_unconfirmed_adapter_kill_by_identity_stays_unconfirmed():
    node = _Node(alive=True, kills=True)
    m = _mgr(node, _no_harness)
    assert m._adapter(_e(), _handle()) is M.UNCONFIRMED
    assert node.identity_kills == [_handle()]


def test_a_harness_registry_stub_error_ends_the_execution_instead_of_raising():
    def stub(hid):
        raise PolicyStubError('not served')
    m = _mgr(_Node(), stub)
    assert m._adapter(_e()) is None
    assert 'lost' in [name for name, _ in m.calls]


def test_an_intent_execution_with_sequence_zero_is_refused_without_a_harness():
    m = _mgr(_Node(), _no_harness)
    assert m._adapter(_e(state='INTENT', process_seq=0)) is None
    names = [name for name, _ in m.calls]
    assert 'refuse' in names and 'lost' not in names
