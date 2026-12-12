"""fyq1583 (Qwen T-2766 F2, F4 and F5; owner Q310 and Q309, 2026-12-12).

F2: `_tombstone` wrote the registry's end line only when no `ended` record existed, so an
unreadable `ended` of a spawn that began left the registry without an end and boot probed it
again on every start. The end line is written whenever a spawn may have run.

F4: a transient OSError reading a refused tombstone made `_ended_provenance` answer 'unknown',
so the refusal was charged LOST at once. An OSError is now retried under the unconfirmed grace
(Q310), and a refusal read on a later pass still REFUSEs uncharged.

F5 (reverted in review, fyq1583b): a `{exit_code: null, at}` tombstone of a process that may
have run keeps reading its own stream's result, as test_g24 [no-code] pins; only a refused start
(`error` key) and a reconciled tombstone skip the scan.

Same rig as tests/test_fyq1455_restart_crash_window.py: a real temp database, no process started.
"""

import json
import os

from archeus.harnesses import base
from archeus.harnesses.claude_code.adapter import ClaudeCodeAdapter
from archeus.infra.paths import ExecPaths, processes_registry
from archeus.node.local import LocalNode
from test_fyq1455_restart_crash_window import _intent_with_marker, db, home, x  # noqa: F401
from v1.integration.test_execution import Rig


def test_an_unreadable_ended_record_still_gets_the_registry_end_line(x, db):
    eid = _intent_with_marker(x)
    with open(ExecPaths(eid).ended, 'w', encoding='utf-8') as f:
        f.write('{"exit_code": 0,')            # torn: 'unknown', the tombstone exists
    os.makedirs(os.path.dirname(processes_registry()), exist_ok=True)
    with open(processes_registry(), 'a', encoding='utf-8') as f:   # the spawn line of this run
        f.write(json.dumps({'op': 'spawn', 'execution_id': eid, 'process_seq': 1, 'pid': 4242,
                            'create_time': 7.0, 'argv0': 'claude_code', 'started_at': 1.0}) + '\n')
    second = Rig(db)

    second.manager.boot()

    # boot compacts the registry to unended spawns: an end line must have closed this one
    assert eid not in [x_['execution_id'] for x_ in LocalNode.unended()]


def test_a_refusal_whose_ended_read_fails_once_is_still_refused_on_the_next_pass(
        x, db, monkeypatch):
    eid = _intent_with_marker(x)
    base.mark_ended(ExecPaths(eid), None, error='the spawn was refused')
    ended_path = ExecPaths(eid).ended
    real_read = base.read_json
    failed = []

    def flaky_read(path):
        if path == ended_path and not failed:
            failed.append(path)
            raise OSError('transient read fault')
        return real_read(path)

    monkeypatch.setattr(base, 'read_json', flaky_read)
    first = Rig(db)
    first.manager.boot()
    assert failed, 'the transient fault was not hit'
    e = first.state(eid)
    assert e.state == 'INTENT' and not e.charged          # retried, not charged LOST

    second = Rig(db)
    second.manager.boot()

    e = second.state(eid)
    assert (e.state, e.charged) == ('ABANDONED', False)


def test_a_null_exit_tombstone_reads_the_result_in_its_own_stream(tmp_path):
    base._write_json(str(tmp_path / 'ended'), {'exit_code': None, 'at': 1.0})
    with open(str(tmp_path / 'stream.jsonl'), 'w', encoding='utf-8') as f:
        f.write('{"type": "result", "is_error": false}\n')
    handle = base.ProcessHandle('exe-null-exit', 4242, 7.0, str(tmp_path))
    assert ClaudeCodeAdapter().status(handle) == base.ProcStatus('exited', 0)


def test_a_refused_start_tombstone_does_not_read_the_stream(tmp_path):
    base._write_json(str(tmp_path / 'ended'), {'exit_code': None, 'error': 'refused'})
    with open(str(tmp_path / 'stream.jsonl'), 'w', encoding='utf-8') as f:
        f.write('{"type": "result", "is_error": false}\n')
    handle = base.ProcessHandle('exe-refused', 4242, 7.0, str(tmp_path))
    assert ClaudeCodeAdapter().status(handle) == base.ProcStatus('exited', None)
