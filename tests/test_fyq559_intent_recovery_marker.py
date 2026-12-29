"""FYQ-559: isolated INTENT recovery reads the spawning marker before it decides.

An isolated execution whose Core died after the spawning marker was written but before
`pid.json` was (harnesses/base.py spawn) has a process that may exist. Restart
reconciliation must charge it (LOST -> reconciled_kill), as p11-design-gate §15.3 does for
non-isolated executions, and not end it uncharged as "no process was started". Without a
marker nothing was started and the uncharged ABANDONED is right.

Drives `ExecutionManager._reconcile_isolated` with real marker / `ended` files under a
temporary run directory; only the node and the `_do` transaction are recorders.
"""

import json
import os
from types import SimpleNamespace

from archeus.core.application import executions as X
from archeus.core.domain import ids
from archeus.core.execution import manager as M
from archeus.infra import paths as infra_paths
from archeus.infra.paths import ExecPaths
from archeus.node import isolation as iso


class _Node:
    id = 'fyq559-node'

    def __init__(self):
        self.registry = []

    def _registry(self, line):
        self.registry.append(line)

    def alive(self, handle):
        return False

    def kill(self, adapter, handle, reason=None):
        raise AssertionError('nothing is alive: no kill expected')


def _manager(calls):
    m = M.ExecutionManager.__new__(M.ExecutionManager)
    m._procs = {}
    m._unconfirmed_since = {}
    m._noted = set()
    m._isolation_fault = None
    m.node = _Node()
    m._do = lambda command, **kw: calls.append((command, kw))
    return m


def _intent(execution_id):
    return SimpleNamespace(id=execution_id, state='INTENT', usage=0, stream_offset=0,
                           isolated=True, process_seq=1, seed_revision=None,
                           harness_id='h', pid=None)


def _record(execution_id):
    return iso.IsolationRecord(execution_id=execution_id, profile='p', state='established',
                               reason='')


def _run_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(infra_paths, 'run_dir', lambda: str(tmp_path))


def _write(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(obj, f)


def test_intent_with_marker_and_no_pid_is_charged_lost(tmp_path, monkeypatch):
    _run_dir(tmp_path, monkeypatch)
    execution_id = ids.new_id('execution')
    paths = ExecPaths(execution_id)
    _write(paths.spawning, {'execution_id': execution_id, 'attempt': 1, 'process_seq': 1,
                            'at': 0})
    calls = []
    m = _manager(calls)

    assert m._reconcile_isolated(_intent(execution_id), 'adapter', _record(execution_id),
                                 None, False) is True

    assert [c for c, _ in calls] == [X.lost]
    assert calls[0][1]['reason'] == 'a spawn was begun and never confirmed'
    assert os.path.exists(paths.ended)


def test_intent_with_marker_and_ended_tombstone_is_refused_uncharged(tmp_path, monkeypatch):
    # a refused start leaves the marker and an `ended` tombstone and no pid: nothing ran
    _run_dir(tmp_path, monkeypatch)
    execution_id = ids.new_id('execution')
    paths = ExecPaths(execution_id)
    _write(paths.spawning, {'execution_id': execution_id, 'attempt': 1, 'process_seq': 1,
                            'at': 0})
    # the shape base._refuse writes for a refused spawn (fyq1575: `error` is what makes it one)
    _write(paths.ended, {'exit_code': None, 'at': 0, 'error': 'the spawn was refused'})
    calls = []
    m = _manager(calls)

    assert m._reconcile_isolated(_intent(execution_id), 'adapter', _record(execution_id),
                                 None, False) is True

    assert [c for c, _ in calls] == [X.refuse]


def test_intent_with_no_marker_is_still_abandoned_uncharged(tmp_path, monkeypatch):
    _run_dir(tmp_path, monkeypatch)
    execution_id = ids.new_id('execution')
    calls = []
    m = _manager(calls)

    assert m._reconcile_isolated(_intent(execution_id), 'adapter', _record(execution_id),
                                 None, False) is True

    assert calls == [(X.refuse, {'execution_id': execution_id,
                                 'reason': 'no process was started',
                                 'stop_reason': 'binding'})]
