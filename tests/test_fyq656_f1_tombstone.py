"""fyq656 F1: restart reconciliation of an isolated execution must collect Core's own `ended`
tombstone before it charges the execution LOST (PV-20 design §3.7: an `ended` tombstone Core
wrote is collected; a process that left no exit is LOST).

A crash between the tombstone write (manager `_collect` -> `node.ended`) and the end
transaction leaves a RUNNING execution whose process is gone, whose `ended` tombstone holds
Core's observed exit, and whose end was never recorded. Before the fix it was written as LOST.

The manager is built with `__new__`; the node, `_do`, `_tombstone` and `_collect_gone` are
recorders, so no process, subprocess or clock is touched. The contract files are real files in
a temp run directory (the execution's own directory layout), and ARCHEUS_HOME and
CLAUDE_CONFIG_DIR point into tmp_path.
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


def _e(eid, state='RUNNING', process_seq=1):
    return SimpleNamespace(id=eid, state=state, isolated=True, process_seq=process_seq,
                           usage=None, stream_offset=0, stop_reason=None)


def _iso():
    return SimpleNamespace(state='ready', failure=None, reason=None)


def _contract(run, eid, *, marker_seq=1, ended=None):
    """The process I/O contract files of one spawned process, as Core leaves them."""
    paths = RealExecPaths(eid, run=run)
    os.makedirs(paths.dir)
    base._write_json(paths.spawning, {'execution_id': eid, 'attempt': 1,
                                      'process_seq': marker_seq, 'at': 1.0})
    base._write_json(paths.pid, {'pid': 4242, 'create_time': 7.0, 'process_seq': 1})
    if ended is not None:
        base._write_json(paths.ended, ended)
    return base.ProcessHandle(eid, 4242, 7.0, paths.dir)


def test_a_core_tombstone_with_an_exit_is_collected_not_charged_lost(run):
    # F1 / design §3.7: Core wrote `ended` (exit 0) and crashed before record_end
    eid = ids.new_id('execution')
    handle = _contract(run, eid, ended={'exit_code': 0, 'at': 2.0})
    m = _mgr()
    assert m._reconcile_isolated(_e(eid), 'adapter', _iso(), handle, False) is True
    assert m.events == [('collect_gone', eid)]


def test_a_reconciled_tombstone_with_no_exit_is_still_lost(run):
    # a tombstone Core wrote at a restart (exit None) is no observed exit: LOST as before
    eid = ids.new_id('execution')
    handle = _contract(run, eid, ended={'exit_code': None, 'at': 2.0, 'reconciled': True})
    m = _mgr()
    assert m._reconcile_isolated(_e(eid), 'adapter', _iso(), handle, False) is True
    assert m.events[0] == ('tombstone', eid)
    assert m.events[1] == ('do', X.lost, {
        'execution_id': eid,
        'reason': 'Core restarted; the isolated process is gone and left no exit'})


def test_a_tombstone_for_another_process_seq_is_not_this_process_exit(run):
    # the spawn marker names process 2 while the execution is on process 1: not this process
    eid = ids.new_id('execution')
    handle = _contract(run, eid, marker_seq=2, ended={'exit_code': 0, 'at': 2.0})
    m = _mgr()
    assert m._reconcile_isolated(_e(eid), 'adapter', _iso(), handle, False) is True
    assert m.events[1][0] == 'do' and m.events[1][1] is X.lost
    assert ('collect_gone', eid) not in m.events
