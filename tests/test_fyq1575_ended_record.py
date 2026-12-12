"""fyq1575 (Qwen T-2766 F1 and F3; owner Q310, 2026-12-12).

F1: an `ended` record that cannot be read with an OSError (here: a directory where the file
should be) made adapter.status raise, so the restart boot and every manager pass failed. The
owner's rule: such a dead process is charged LOST after the usual grace, never retried forever,
never raised out of the manager.

F3: `_ended_provenance` answered 'refused' for any `ended` object without `reconciled: true`, so
the `{exit_code, at}` tombstone that LocalNode.ended writes after a real exit was read as a
spawn that never started, and the execution ended uncharged. Only a refused spawn writes
`error` with exit_code None (base._refuse) and is REFUSEd.

Same rig as tests/test_fyq1455_restart_crash_window.py: a real temp database, no process started.
"""

import os
from types import SimpleNamespace

from archeus.harnesses import base
from archeus.harnesses.claude_code.adapter import ClaudeCodeAdapter
from archeus.infra.paths import ExecPaths
from test_fyq1455_restart_crash_window import _intent_with_marker, db, home, x  # noqa: F401
from v1.integration.test_execution import Rig


def test_an_ended_record_that_cannot_be_read_is_no_readable_exit(tmp_path):
    os.mkdir(os.path.join(str(tmp_path), 'ended'))
    handle = base.ProcessHandle('exe-ended-dir', 4242, 7.0, str(tmp_path))
    assert ClaudeCodeAdapter().status(handle) == base.ProcStatus('exited', None)


def test_an_ended_directory_of_a_dead_process_ends_lost_and_boot_survives(x, db):
    eid = _intent_with_marker(x)
    paths = ExecPaths(eid)
    base._write_json(paths.pid, {'pid': 4242, 'create_time': 7.0,
                                 'process_seq': x.state(eid).process_seq or 1})
    os.mkdir(paths.ended)
    second = Rig(db)
    second.manager.registry = SimpleNamespace(get=lambda harness_id: ClaudeCodeAdapter())

    second.manager.boot()

    e = second.state(eid)
    assert (e.state, e.exit_reason, e.charged) == ('ENDED_KILLED', 'lost', True)


def test_an_exit_tombstone_without_error_is_not_a_refused_spawn(x, db):
    eid = _intent_with_marker(x)
    base._write_json(ExecPaths(eid).ended, {'exit_code': 0, 'at': 1.0})
    second = Rig(db)

    second.manager.boot()

    e = second.state(eid)
    assert (e.state, e.exit_reason, e.charged) == ('ENDED_KILLED', 'lost', True)


def test_an_empty_error_key_is_still_a_refused_start_in_the_adapter(tmp_path):
    # Owner Q309: refused start = the 'error' key is present, not truthy (as in harnesses/fake.py)
    base._write_json(os.path.join(str(tmp_path), 'ended'), {'exit_code': None, 'error': ''})
    with open(os.path.join(str(tmp_path), 'stream.jsonl'), 'w', encoding='utf-8') as f:
        f.write('{"type": "result", "is_error": false}\n')
    handle = base.ProcessHandle('exe-empty-error', 4242, 7.0, str(tmp_path))
    assert ClaudeCodeAdapter().status(handle) == base.ProcStatus('exited', None)


def test_a_refused_spawn_tombstone_with_its_error_still_refuses_uncharged(x, db):
    eid = _intent_with_marker(x)
    base.mark_ended(ExecPaths(eid), None, error='the spawn was refused')
    second = Rig(db)

    second.manager.boot()

    e = second.state(eid)
    assert (e.state, e.charged) == ('ABANDONED', False)
