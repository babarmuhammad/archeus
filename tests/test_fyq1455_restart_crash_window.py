"""fyq1455 (Codex design-v1-r88): two restart-recovery defects, on a real temp database and
temp run folder. No process is started: the execution is INTENT with a spawning marker and no
live pid, and the Claude Code adapter is only asked about a dead pid.

r88-1: reconcile writes the `reconciled` tombstone, then a crash before its LOST commits. The
next boot read the tombstone as a refused spawn (nothing ran) and ended the execution ABANDONED
and uncharged; p11 15.3 says it is LOST and charged.

r88-2: a dead process whose `ended` record is unreadable (bad JSON, or a JSON value that is not
an object) made adapter.status raise, so every boot failed and the execution never reached LOST.
"""

import os
from types import SimpleNamespace

import pytest

from archeus.core.application import executions as X
from archeus.core.domain import entities
from archeus.harnesses import base
from archeus.harnesses.claude_code.adapter import ClaudeCodeAdapter
from archeus.infra.db import Database
from archeus.infra.paths import ExecPaths
from archeus.node.local import LocalNode
from v1.integration.test_execution import Rig, task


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
    out = x.dispatch(mid)
    eid = out['execution_id']
    x.do(X.prepare_process, execution_id=eid, token_digest=X.token_hash('t'), workdir=None,
         branch=None, process_seq=1, isolated=False)
    base._write_json(ExecPaths(eid).spawning,
                     {'execution_id': eid, 'attempt': 1, 'process_seq': 1, 'at': 1.0})
    return eid


def test_a_crash_after_the_reconciled_tombstone_is_charged_lost_on_the_next_boot(x, db):
    eid = _intent_with_marker(x)
    first = Rig(db)
    real_do = first.manager._do

    def crash_before_lost(command, **kw):
        if command is X.lost:
            raise RuntimeError('crash between the tombstone and the LOST commit')
        return real_do(command, **kw)

    first.manager._do = crash_before_lost
    with pytest.raises(RuntimeError):
        first.manager._reconcile_one(first.state(eid), False)
    assert base.read_json(ExecPaths(eid).ended)['reconciled'] is True
    assert x.state(eid).state == 'INTENT'

    second = Rig(db)
    second.manager.boot()

    e = second.state(eid)
    assert (e.state, e.exit_reason, e.charged) == ('ENDED_KILLED', 'lost', True)
    assert len(second.all(entities.UsageLedger, execution_id=eid)) == 1


@pytest.mark.parametrize('ended_text', ['{"exit_code": 0,', '[]', '[1]'])
def test_an_unreadable_ended_record_of_a_dead_process_ends_lost_and_boot_survives(
        x, db, ended_text):
    eid = _intent_with_marker(x)
    paths = ExecPaths(eid)
    base._write_json(paths.pid, {'pid': 4242, 'create_time': 7.0,
                                 'process_seq': x.state(eid).process_seq or 1})
    with open(paths.ended, 'w', encoding='utf-8') as f:
        f.write(ended_text)
    second = Rig(db)
    second.manager.registry = SimpleNamespace(get=lambda harness_id: ClaudeCodeAdapter())

    second.manager.boot()

    e = second.state(eid)
    assert (e.state, e.exit_reason, e.charged) == ('ENDED_KILLED', 'lost', True)


def test_an_unreadable_ended_record_is_no_readable_exit(tmp_path):
    handle = base.ProcessHandle('exe-unreadable', 4242, 7.0, str(tmp_path))
    with open(os.path.join(str(tmp_path), 'ended'), 'w', encoding='utf-8') as f:
        f.write('{"exit_code": 0,')
    assert ClaudeCodeAdapter().status(handle) == base.ProcStatus('exited', None)
