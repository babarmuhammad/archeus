"""Q91 (owner answer r60): an UNCONFIRMED execution is retried each pass, logged once, and
ended LOST only after UNCONFIRMED_LOST_S. A corrupt pid record is unconfirmed, not gone.
Fake clock and fake node only: no process, no native call."""

import os
from types import SimpleNamespace

import pytest

from archeus.core.application import executions as X
from archeus.core.domain import ids
from archeus.core.execution import manager as M
from archeus.harnesses import base
from archeus.infra.paths import ExecPaths


class _Node:
    def __init__(self, files):
        self._files = files
        self.lines = []

    def files(self, execution_id):
        return self._files(execution_id)

    def alive(self, handle):
        return False

    def _registry(self, line):
        self.lines.append(line)


@pytest.fixture
def clock(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(M.time, 'monotonic', lambda: now[0])
    return now


def _mgr(node, adapter=lambda e, handle=None: M.UNCONFIRMED):
    m = M.ExecutionManager.__new__(M.ExecutionManager)
    m.node, m.calls, m.adapter_calls = node, [], []
    m._procs, m._noted, m._unconfirmed_since = {}, set(), {}
    m._do = lambda command, **kw: m.calls.append((command.__name__, kw)) or {'refused': False}
    m._tombstone = lambda e: m.calls.append(('tombstone', {}))
    m._reload = lambda e: e

    def _adapter(e, handle=None):
        m.adapter_calls.append(handle)
        return adapter(e, handle)
    m._adapter = _adapter
    return m


def _e(eid=None):
    return SimpleNamespace(id=eid or ids.new_id('execution'), state='RUNNING', isolated=False,
                           process_seq=1, pid=None, usage=None, stream_offset=0,
                           stop_reason=None, context=None, harness_id='fake')


def _names(m):
    return [name for name, _ in m.calls]


BAD_PIDS = ['x', [1, 2], {'create_time': 7.0, 'process_seq': 1},
            {'pid': '4242', 'create_time': 7.0, 'process_seq': 1},
            {'pid': 4242, 'process_seq': 1}]


@pytest.mark.parametrize('bad', BAD_PIDS, ids=['str', 'list', 'no-pid', 'str-pid', 'no-create'])
def test_an_unreadable_pid_record_is_unconfirmed_not_tombstoned(bad):
    m = _mgr(_Node(lambda eid: (None, bad, False)))
    assert m._reconcile_one(_e(), False) is False
    assert m.adapter_calls == [] and m.calls == []


@pytest.mark.parametrize('content', ['null', '{"pid": 42'], ids=['null', 'torn'])
def test_a_null_or_torn_pid_file_is_unconfirmed(tmp_path, monkeypatch, content):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path))
    e = _e()
    os.makedirs(ExecPaths(e.id).dir, exist_ok=True)
    with open(ExecPaths(e.id).pid, 'w', encoding='utf-8') as f:
        f.write(content)
    node = _Node(lambda eid: (None, base.read_json(ExecPaths(eid).pid), False))
    m = _mgr(node, adapter=lambda e, handle=None: pytest.fail('the adapter must not be reached'))
    assert m._reconcile_one(e, False) is False
    assert m.calls == []


def test_an_unconfirmed_pid_record_is_lost_only_after_the_limit(clock):
    m = _mgr(_Node(lambda eid: (None, 'x', False)))
    e = _e()
    assert m._reconcile_one(e, False) is False
    clock[0] += M.UNCONFIRMED_LOST_S - 1
    assert m._reconcile_one(e, False) is False and 'lost' not in _names(m)
    clock[0] += 1
    assert m._reconcile_one(e, False) is True
    assert _names(m) == ['tombstone', 'lost']
    assert str(int(M.UNCONFIRMED_LOST_S)) in m.calls[1][1]['reason']


def test_a_confirmed_alive_process_is_never_ended_by_the_limit(clock):
    handle_pid = {'pid': 4242, 'create_time': 7.0, 'process_seq': 1}
    m = _mgr(_Node(lambda eid: (None, handle_pid, False)))
    e = _e()
    assert m._reconcile_one(e, False) is False
    clock[0] += M.UNCONFIRMED_LOST_S
    assert m._reconcile_one(e, False) is False
    assert not {'tombstone', 'lost'} & set(_names(m))
    assert len(m.adapter_calls) == 2


def test_an_unconfirmed_execution_logs_one_warning_per_op(caplog):
    node = _Node(lambda eid: (None, 'x', False))
    m = _mgr(node)
    e = _e()
    with caplog.at_level('WARNING'):
        for _ in range(3):
            m._reconcile_one(e, False)
    warned = [r for r in caplog.records if 'unconfirmed' in r.getMessage()]
    assert len(warned) == 1
    assert [line['op'] for line in node.lines] == ['unconfirmed']
    assert (e.id, 'unconfirmed') in m._noted


def test_the_clock_restarts_once_the_execution_is_confirmed_again(clock):
    state = {'pid': 'x'}
    adapter = lambda e, handle=None: None if state['pid'] is None else M.UNCONFIRMED
    m = _mgr(_Node(lambda eid: (None, state['pid'], False)), adapter=adapter)
    e = _e()
    assert m._reconcile_one(e, False) is False
    clock[0] += 500
    state['pid'] = None
    assert m._reconcile_one(e, False) is True        # confirmed gone: the clock is dropped
    state['pid'] = 'x'
    assert m._reconcile_one(e, False) is False
    clock[0] += M.UNCONFIRMED_LOST_S - 1
    assert m._reconcile_one(e, False) is False and 'lost' not in _names(m)
