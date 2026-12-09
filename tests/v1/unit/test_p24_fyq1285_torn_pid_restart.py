"""fyq1285 (triage-qwen-r62-a T-2636 rows 5 and 6): a restart pass must not die on an
unreadable pid.json, and an isolated execution with a torn pid.json must reach the isolated
reconciliation rather than the unconfirmed grace. Fake node and fake clock only."""

import os
from types import SimpleNamespace

import pytest

from archeus.core.domain import ids
from archeus.core.execution import manager as M
from archeus.node.local import LocalNode
from archeus.infra.paths import ExecPaths


class _Node:
    def __init__(self, files, iso=None):
        self._files = files
        self._iso = iso
        self.lines = []

    def files(self, execution_id):
        return self._files(execution_id)

    def alive(self, handle):
        return False

    def isolation_record(self, execution_id):
        return self._iso

    def _registry(self, line):
        self.lines.append(line)


def _e(isolated=False):
    return SimpleNamespace(id=ids.new_id('execution'), state='RUNNING', isolated=isolated,
                           process_seq=1, pid=None, usage=None, stream_offset=0,
                           stop_reason=None, context=None, harness_id='fake')


def _mgr(node):
    m = M.ExecutionManager.__new__(M.ExecutionManager)
    m.node, m.calls, m.adapter_calls = node, [], []
    m._procs, m._noted, m._unconfirmed_since = {}, set(), {}
    m._do = lambda command, **kw: m.calls.append((command.__name__, kw)) or {'refused': False}
    m._tombstone = lambda e: m.calls.append(('tombstone', {}))
    m._reload = lambda e: e

    def _adapter(e, handle=None):
        m.adapter_calls.append(handle)
        return 'adapter'
    m._adapter = _adapter
    return m


def _raise(exc):
    def files(eid):
        raise exc
    return files


def test_a_permission_error_reading_the_pid_file_does_not_escape_the_pass():
    m = _mgr(_Node(_raise(PermissionError(13, 'Permission denied'))))
    assert m._reconcile_one(_e(), False) is False
    assert m.adapter_calls == [] and m.calls == []


def test_an_isolated_execution_with_a_torn_pid_file_reaches_reconcile_isolated(monkeypatch):
    iso = SimpleNamespace(state='running', failure=None, reason=None)
    m = _mgr(_Node(_raise(ValueError('Expecting value')), iso=iso))
    seen = []
    monkeypatch.setattr(m, '_reconcile_isolated',
                        lambda e, adapter, record, handle, disarmed:
                        seen.append((adapter, record, handle, disarmed)) or True)
    e = _e(isolated=True)
    assert m._reconcile_one(e, False) is True
    assert seen == [('adapter', iso, None, False)]
    assert m.calls == []


@pytest.mark.xfail(strict=True, reason='OWNER: a torn spawning marker currently forces '
                   'UNCONFIRMED (LocalNode.files raises ValueError); making it read as a '
                   'missing marker needs node.files to tolerate it (archeus/node/local.py, '
                   'outside fyq1285). Recommendation: keep UNCONFIRMED, it is the safe reading')
def test_a_torn_spawning_marker_takes_the_missing_marker_path(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path))
    e = _e()
    paths = ExecPaths(e.id)
    os.makedirs(paths.dir, exist_ok=True)
    with open(paths.spawning, 'w', encoding='utf-8') as f:
        f.write('{"process_seq": 1')
    m = _mgr(_Node(LocalNode.files))
    m._reconcile_one(e, False)
    assert m.calls and m.calls[0][0] == 'refuse'
