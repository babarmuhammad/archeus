"""fyq1519 (Qwen T-2738 F2, F3): ClaudeCodeAdapter.status on an ended record.

F2: a reconciled tombstone ({'exit_code': None, 'reconciled': True}) holds no exit code, so
status() scanned the stream and took its last result as the exit (is_error False -> 0). The
restart then collected a process that never reported an exit as SUCCESS. A reconciled tombstone
is no exit: ('exited', None) without a scan.

F3: an OSError reading `ended` (a transient permission fault) was turned into ('exited', None),
a definitive end. It must propagate, so the orphan loop retries on the next pass. A corrupt file
(ValueError) stays ('exited', None): it is never going to read better.
"""

import json
import os
from types import SimpleNamespace

import pytest

from archeus.core.application import executions as X
from archeus.harnesses import base
from archeus.harnesses.claude_code.adapter import ClaudeCodeAdapter
from archeus.infra.db import Database
from archeus.infra.paths import ExecPaths
from archeus.node.local import LocalNode
from v1.integration.test_execution import Rig, task


def _handle(exec_dir):
    return base.ProcessHandle('exe-fyq1519', 4242, 7.0, str(exec_dir))


def _write_stream_success(exec_dir):
    with open(os.path.join(str(exec_dir), 'stream.jsonl'), 'w', encoding='utf-8') as f:
        f.write(json.dumps({'type': 'result', 'is_error': False}) + '\n')


def test_a_reconciled_tombstone_never_takes_the_stream_result_as_exit(tmp_path):
    handle = _handle(tmp_path)
    with open(os.path.join(str(tmp_path), 'ended'), 'w', encoding='utf-8') as f:
        json.dump({'exit_code': None, 'reconciled': True}, f)
    _write_stream_success(tmp_path)
    assert ClaudeCodeAdapter().status(handle) == base.ProcStatus('exited', None)


def test_an_unreadable_ended_file_is_no_readable_exit_not_an_error(tmp_path, monkeypatch):
    # fyq1575 (owner Q310): an OSError on the ended record is no readable exit; the manager's
    # grace then charges the execution LOST, so the pass never raises
    handle = _handle(tmp_path)
    real_read = base.read_json

    def denied(path):
        if os.path.basename(path) == 'ended':
            raise PermissionError(13, 'denied', path)
        return real_read(path)

    monkeypatch.setattr(base, 'read_json', denied)
    assert ClaudeCodeAdapter().status(handle) == base.ProcStatus('exited', None)


def test_a_corrupt_ended_file_is_still_no_readable_exit(tmp_path):
    handle = _handle(tmp_path)
    with open(os.path.join(str(tmp_path), 'ended'), 'w', encoding='utf-8') as f:
        f.write('{"exit_code": 0,')
    _write_stream_success(tmp_path)
    assert ClaudeCodeAdapter().status(handle) == base.ProcStatus('exited', None)


# ---- thin slice: the restart path (manager._collect_gone) must not collect it as success ----

@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude'))
    monkeypatch.delenv('ARCHEUS_EXECUTION_ID', raising=False)
    return tmp_path


@pytest.fixture
def db(home):
    d = Database.open()
    yield d
    d.close()


@pytest.fixture
def x(db):
    rig = Rig(db)
    yield rig
    rig.cleanup()
    LocalNode.clear_estop()


def _intent_with_marker(x):
    mid = x.ready(task('t1', 'write_repo'))
    eid = x.dispatch(mid)['execution_id']
    x.do(X.prepare_process, execution_id=eid, token_digest=X.token_hash('t'), workdir=None,
         branch=None, process_seq=1, isolated=False)
    base._write_json(ExecPaths(eid).spawning,
                     {'execution_id': eid, 'attempt': 1, 'process_seq': 1, 'at': 1.0})
    return eid


def test_a_reconciled_execution_on_restart_is_not_collected_as_success(x, db):
    eid = _intent_with_marker(x)
    paths = ExecPaths(eid)
    base._write_json(paths.pid, {'pid': 4242, 'create_time': 7.0,
                                 'process_seq': x.state(eid).process_seq or 1})
    base._write_json(paths.ended, {'exit_code': None, 'reconciled': True})
    _write_stream_success(os.path.dirname(paths.ended))
    second = Rig(db)
    second.manager.registry = SimpleNamespace(get=lambda harness_id: ClaudeCodeAdapter())

    second.manager.boot()

    e = second.state(eid)
    assert e.state != 'ENDED_SUCCESS'
    assert (e.state, e.exit_reason) == ('ENDED_KILLED', 'lost')
