"""fyq690: restart reconciliation of an isolated PAUSING or HANDING_OFF execution must collect
Core's own `ended` tombstone before it falls back to the record alone (PV-20 design §3.7; ADR-0053
§7 A7: a non-zero exit in PAUSING is ENDED_ERROR, a zero exit in HANDING_OFF is ENDED_HANDOFF).

Before the fix the state branches ran first: PAUSING became PAUSED and HANDING_OFF was ended
killed, whatever exit Core had observed and tombstoned.
"""

import json
import os
from types import SimpleNamespace

import pytest

from archeus.core.application import executions as X
from archeus.core.domain import ids
from archeus.core.execution import manager as manager_mod
from archeus.core.execution.manager import ExecutionManager
from archeus.harnesses import base
from archeus.infra.paths import ExecPaths as RealExecPaths


class Node:
    def __init__(self, events):
        self.events = events

    def alive(self, handle):
        return False

    def kill(self, adapter, handle, reason=None):
        self.events.append(('kill', reason))
        return 'killed'


@pytest.fixture
def run(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude'))
    root = str(tmp_path / 'run')
    monkeypatch.setattr(manager_mod, 'ExecPaths', lambda eid: RealExecPaths(eid, run=root))
    return root


def _mgr():
    events = []
    m = ExecutionManager.__new__(ExecutionManager)
    m._procs = {}
    m._unconfirmed_since = {}
    m._noted = set()
    m._isolation_fault = None
    m.events = events
    m.node = Node(events)
    m._do = lambda command, **kw: events.append(('do', command, kw))
    m._tombstone = lambda e: events.append(('tombstone', e.id))
    m._collect_gone = lambda e, adapter, handle: events.append(('collect_gone', e.id)) or True
    return m


def _e(eid, state, process_seq=1):
    return SimpleNamespace(id=eid, state=state, isolated=True, process_seq=process_seq,
                           usage=None, stream_offset=0, stop_reason=None)


def _iso():
    return SimpleNamespace(state='ready', failure=None, reason=None)


def _contract(run, eid, *, ended):
    paths = RealExecPaths(eid, run=run)
    os.makedirs(paths.dir)
    base._write_json(paths.spawning, {'execution_id': eid, 'attempt': 1,
                                      'process_seq': 1, 'at': 1.0})
    base._write_json(paths.pid, {'pid': 4242, 'create_time': 7.0, 'process_seq': 1})
    base._write_json(paths.ended, ended)
    return base.ProcessHandle(eid, 4242, 7.0, paths.dir)


@pytest.mark.parametrize('state,exit_code', [('PAUSING', 1), ('HANDING_OFF', 0)])
def test_a_core_tombstone_is_collected_before_the_state_alone_decides(run, state, exit_code):
    eid = ids.new_id('execution')
    handle = _contract(run, eid, ended={'exit_code': exit_code, 'at': 2.0})
    m = _mgr()
    assert m._reconcile_isolated(_e(eid, state), 'adapter', _iso(), handle, False) is True
    assert m.events == [('collect_gone', eid)]


def test_a_reconciled_tombstone_in_pausing_still_takes_the_state_path(run):
    # a restart tombstone (exit None) is no observed exit: PAUSING keeps its record-driven PAUSED
    eid = ids.new_id('execution')
    handle = _contract(run, eid, ended={'exit_code': None, 'at': 2.0, 'reconciled': True})
    m = _mgr()
    assert m._reconcile_isolated(_e(eid, 'PAUSING'), 'adapter', _iso(), handle, False) is True
    ((kind, command, kw),) = [x for x in m.events if x[0] == 'do']
    assert command is X.record_end and kw['core_halt'] is True
