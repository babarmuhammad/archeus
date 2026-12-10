"""fyq1341 (triage-qwen-r65-1340 T-2675 F1, T-2679 F1, T-2682 F4): the success-lane adapter
note is scrubbed like the error lane (fixed); the two reconcile pins that conflict with the
owner-safe behaviour stay as strict OWNER xfails (the fyq1313 pins assert the current
behaviour and are not changed). Fake node, fake clock and recording _do only: no process,
no native call."""
from types import SimpleNamespace
import pytest
from archeus.core.domain import ids
from archeus.core.application import resources as R
from archeus.core.execution import manager as M


class _Node:
    def __init__(self, files=None, iso=None, live_pid=None):
        self._files = files
        self._iso = iso
        self._live_pid = live_pid
        self.kills = []

    def files(self, execution_id):
        return self._files(execution_id)

    def alive(self, handle):
        return handle is not None and handle.pid == self._live_pid

    def kill(self, adapter, handle, reason):
        self.kills.append((handle.pid, handle.create_time, reason))
        return True

    def isolation_record(self, execution_id):
        return self._iso

    def _registry(self, line):
        pass


@pytest.fixture
def clock(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(M.time, 'monotonic', lambda: now[0])
    return now


def _raise(exc):
    def files(execution_id):
        raise exc
    return files


def _iso(pid=None, create_time=None):
    return SimpleNamespace(state='established', failure='', reason='', pid=pid,
                           create_time=create_time)


def _e(state='RUNNING', isolated=False):
    return SimpleNamespace(id=ids.new_id('execution'), state=state, isolated=isolated,
                           process_seq=1, pid=None, usage=None, stream_offset=0,
                           stop_reason=None, context=None, harness_id='fake')


def _mgr(node):
    m = M.ExecutionManager.__new__(M.ExecutionManager)
    m.node, m.calls, m.adapter_calls = node, [], []
    m._procs, m._noted, m._unconfirmed_since = {}, set(), {}
    m._do = lambda command, **kw: m.calls.append((command.__name__, kw)) or {'refused': False}
    m._tombstone = lambda e: m.calls.append(('tombstone', {}))
    m._reload = lambda e: e
    m._core_exit = lambda e, handle: False
    m._adapter = lambda e, handle=None: 'adapter'
    return m


def test_a_success_lane_models_note_is_scrubbed_like_the_error_lane():
    caps = SimpleNamespace(models=[], models_note='config read from C:/Users/alice/.claude',
                           usage_measures=set())
    adapter = SimpleNamespace(id='h', capabilities=lambda ref: caps)
    accounts = [{'harness': 'h', 'id': 'a1', 'ref': None, 'home_ref': None}]
    R._account_offers(accounts, [adapter], [{'id': 'h', 'installed': True}])
    assert 'alice' not in accounts[0]['models_note']
