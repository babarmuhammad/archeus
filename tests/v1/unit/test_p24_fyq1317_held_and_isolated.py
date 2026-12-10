"""fyq1317 (P24): a null or unreadable pid record of an isolated execution resolves through its
isolation record, as a torn file does (fyq1285), instead of waiting out the Q91 limit. The
identity-confirmed live process case is an OWNER pin (strict xfail): it conflicts with the
fyq1231 pin test_an_adapter_unconfirmed_kill_follows_the_same_limit, which is kept green.
Fake node and fake clock only: no process, no native call."""

import os
from types import SimpleNamespace

import pytest

from archeus.core.domain import ids
from archeus.core.execution import manager as M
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


def _mgr(files, iso=None, adapter=lambda e, handle=None: M.UNCONFIRMED):
    m = M.ExecutionManager.__new__(M.ExecutionManager)
    m.node, m._procs, m._noted, m._unconfirmed_since = _Node(files), {}, set(), {}
    m.calls, m.adapter_calls = [], []
    m._do = lambda command, **kw: m.calls.append((command.__name__, kw)) or {'refused': False}
    m._tombstone = lambda e: m.calls.append(('tombstone', {}))
    m._reload = lambda e: e
    m._isolation_record = lambda execution_id: iso

    def _adapter(e, handle=None):
        m.adapter_calls.append(handle)
        return adapter(e, handle)
    m._adapter = _adapter

    def _reconcile_isolated(e, adapter, iso, handle, disarmed):
        m.calls.append(('isolated', handle))
        return True
    m._reconcile_isolated = _reconcile_isolated
    return m


def _e(isolated, eid=None):
    return SimpleNamespace(id=eid or ids.new_id('execution'), state='PAUSING', isolated=isolated,
                           process_seq=1, pid=None, usage=None, stream_offset=0,
                           stop_reason=None, context=None, harness_id='fake')


def _names(m):
    return [name for name, _ in m.calls]


BAD_PIDS = ['x', [1, 2], {'create_time': 7.0, 'process_seq': 1},
            {'pid': '4242', 'create_time': 7.0, 'process_seq': 1},
            {'pid': 4242, 'process_seq': 1}]


@pytest.mark.parametrize('bad', BAD_PIDS, ids=['str', 'list', 'no-pid', 'str-pid', 'no-create'])
def test_an_isolated_unreadable_pid_record_is_reconciled_isolated(bad):
    iso = SimpleNamespace(pid=4242, create_time=7.0)
    m = _mgr(lambda eid: (None, bad, False), iso=iso, adapter=lambda e, handle=None: object())
    assert m._reconcile_one(_e(True), False) is True
    assert _names(m) == ['isolated'] and len(m.adapter_calls) == 1


def test_an_isolated_null_pid_file_is_reconciled_isolated(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path))
    e = _e(True)
    os.makedirs(ExecPaths(e.id).dir, exist_ok=True)
    with open(ExecPaths(e.id).pid, 'w', encoding='utf-8') as f:
        f.write('null')
    iso = SimpleNamespace(pid=4242, create_time=7.0)
    m = _mgr(lambda eid: (None, None, False), iso=iso, adapter=lambda e, handle=None: object())
    assert m._reconcile_one(e, False) is True
    assert _names(m) == ['isolated'] and m.adapter_calls[0].pid == 4242


def test_an_isolated_null_pid_file_without_a_record_stays_unconfirmed(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path))
    e = _e(False)
    os.makedirs(ExecPaths(e.id).dir, exist_ok=True)
    with open(ExecPaths(e.id).pid, 'w', encoding='utf-8') as f:
        f.write('null')
    m = _mgr(lambda eid: (None, None, False),
             adapter=lambda e, handle=None: pytest.fail('the adapter must not be reached'))
    assert m._reconcile_one(e, False) is False
    assert m.calls == []


@pytest.mark.xfail(strict=True, reason='OWNER: a process confirmed alive by identity must not '
                   'be ended by the Q91 limit; it conflicts with the fyq1231 pin '
                   'test_an_adapter_unconfirmed_kill_follows_the_same_limit. Recommendation: '
                   'keep it watched and killed by identity each pass, drop the limit for this case.')
def test_a_process_confirmed_alive_is_never_ended_by_the_unconfirmed_limit(clock):
    handle_pid = {'pid': 4242, 'create_time': 7.0, 'process_seq': 1}
    m = _mgr(lambda eid: (None, handle_pid, False))
    e = _e(False)
    assert m._reconcile_one(e, False) is False
    clock[0] += M.UNCONFIRMED_LOST_S + 1
    assert m._reconcile_one(e, False) is False
    assert not {'tombstone', 'lost'} & set(_names(m))
    assert len(m.adapter_calls) == 2
