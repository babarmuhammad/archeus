"""fyq1313 (triage-qwen-r64-1309 T-2650 F1/F2, T-2656 F1, T-2649 F1): an unconfirmed ending
execution is ended as _reconcile_isolated ends the same state; an isolated execution whose
pid file cannot be read keeps the identity handle from its isolation record; a non-dict
index row is an OWNER question (strict xfail, the fyq1277 pin refuses it). Fake node, fake
clock and recording _do only: no process, no native call."""

import json
import os
from types import SimpleNamespace

import pytest

from archeus.core.application import executions as X
from archeus.core.domain import ids
from archeus.core.execution import manager as M
from claude_sessions import diffview, events, jsonstore


class _Node:
    def __init__(self, files=None, iso=None, live_pid=None):
        self._files = files
        self._iso = iso
        self._live_pid = live_pid
        self.kills = []
        self.lines = []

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
        self.lines.append(line)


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

    def _adapter(e, handle=None):
        m.adapter_calls.append(handle)
        return 'adapter'
    m._adapter = _adapter
    return m


@pytest.mark.parametrize('state', ['PAUSING', 'STOPPING', 'HANDING_OFF'])
@pytest.mark.parametrize('isolated', [True, False], ids=['isolated', 'ordinary'])
def test_an_unconfirmed_ending_execution_ends_as_the_isolated_path_ends_it(clock, state, isolated):
    node = _Node(iso=_iso(pid=4242, create_time=7.0) if isolated else None)
    m, e = _mgr(node), _e(state, isolated=isolated)
    assert m._unconfirmed(e) is False
    clock[0] += M.UNCONFIRMED_LOST_S
    assert m._unconfirmed(e) is True
    name, kw = m.calls[-1]
    assert name == 'record_end'
    assert kw['exit_code'] is None and kw['killed'] is True
    assert kw['isolated'] is isolated
    assert bool(kw.get('core_halt')) == (state == 'PAUSING')


def test_an_isolated_execution_with_an_unreadable_pid_file_keeps_its_identity_handle():
    node = _Node(files=_raise(OSError('denied')), iso=_iso(pid=4242, create_time=7.0),
                 live_pid=4242)
    m, e = _mgr(node), _e(isolated=True)
    assert m._reconcile_one(e, False) is True
    assert node.kills == [(4242, 7.0, 'orphaned')]
    assert m.calls[-1][0] == 'lost'


@pytest.fixture
def quiet(monkeypatch):
    monkeypatch.setattr(events, 'record', lambda *a, **k: True)
    monkeypatch.setattr(jsonstore, 'unreadable', set())
    monkeypatch.setattr(jsonstore, 'last_corruption', {})


@pytest.mark.xfail(strict=True, reason='OWNER: tests/test_fyq1277_diffview_index_shape.py pins '
                   'the refusal of an index with a non-dict row; see triage-fyq1313')
def test_a_non_dict_row_in_the_index_does_not_stop_later_records(tmp_path, quiet):
    proj = str(tmp_path / 'proj')
    d = os.path.join(proj, diffview._SNAP_SUBDIR)
    os.makedirs(d)
    with open(os.path.join(d, diffview._INDEX), 'w', encoding='utf-8') as f:
        json.dump([{'ts': 1, 'key': 'k', 'added': 0, 'removed': 0}, 'junk'], f)
    assert diffview.record(proj, None, 'k', 'old', 'new') is True
