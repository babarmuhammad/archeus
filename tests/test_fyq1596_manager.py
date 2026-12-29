"""fyq1596: defects in archeus/core/execution/manager.py (Qwen T-2773 #4, #5; Qwen T-2775 #1, #2;
Codex delta54 P1). Owner Q155 (open call holds the idle clock to OPEN_CALL_HOLD_S) and Q310
(an unreadable spawn record reaches LOST after the unconfirmed grace).

Fake clock, fake node and fake harness from test_fyq1483_request_hold; a real temp database
for the restart rows (test_fyq1455_restart_crash_window)."""

import os
from types import SimpleNamespace

import pytest

from archeus.core.application import executions as X, lifecycle
from archeus.core.execution import manager as M
from archeus.harnesses import base
from archeus.infra.paths import ExecPaths
from test_fyq1455_restart_crash_window import _intent_with_marker, db, home, x  # noqa: F401
from test_fyq1483_request_hold import (  # noqa: F401  (autouse fixtures come with the import)
    _Node, _exe_state, _home, _manager, _pstate, _write_stream, clock)
from v1.integration.test_execution import Rig


def _tool(call_id):
    return {'type': 'tool', 'id': call_id, 'name': 'Bash', 'input': {'command': 'sleep 9999'}}


def _ready(p):
    p['tools_ready'] = True                              # what _fresh sets for a live process
    return p


# ── items 1 and 2: the idle clock ──

def test_an_unreadable_stream_with_an_open_call_is_not_halted_at_the_idle_bound(tmp_path, clock):
    m = _manager(_Node())
    e, p = _exe_state(str(tmp_path / 'work')), _ready(_pstate(str(tmp_path / 'exec')))
    p['unreadable'], p['unreadable_since'] = 'OSError', clock[0]
    m._open_call(p, _tool('toolu_1'), clock[0])
    clock[0] += M.IDLE_OUTPUT_S + 100                    # 1300 s: past the bound, call still open
    assert m._idle(e, p) is False, 'an open call must hold the unreadable bound too (Q155)'
    clock[0] += M.OPEN_CALL_HOLD_S                       # past the 3600 s cap: the call expired
    assert m._idle(e, p) is True


def test_an_offset_error_every_pass_halts_the_execution_eventually(tmp_path, clock):
    exec_dir = str(tmp_path / 'exec')
    _write_stream(os.path.join(exec_dir, 'stream.jsonl'), 5)
    m = _manager(_Node())
    e, p = _exe_state(str(tmp_path / 'work')), _ready(_pstate(exec_dir))

    def unreadable_size(_e):
        raise PermissionError(13, 'locked', 'stream.jsonl')
    m._offset = unreadable_size
    halted = False
    for _ in range(40):                                  # 40 passes of 60 s = 2400 s
        m._tail_budget(e, p)
        if m._idle(e, p):
            halted = True
            break
        clock[0] += 60
    assert halted, 'a stream whose size cannot be read is never halted'


# ── items 3, 4 and 5: the halt and the control in one pass ──

def _watch_rig(tmp_path, clock, row_state='RUNNING', fail_first_stop=False):
    exec_dir = str(tmp_path / 'exec')
    _write_stream(os.path.join(exec_dir, 'stream.jsonl'), 5)
    kills, node = [], _Node()
    node.precompacted = lambda execution_id: False
    node.set_flag = lambda *a, **k: None
    node.kill = lambda adapter, handle, reason: kills.append(reason)
    m = _manager(node)
    row = {'state': row_state, 'stops': []}
    failed = []

    def do(command, **kw):
        m.calls.append((command, kw))
        if command is X.stop:
            row['stops'].append(kw.get('stop_reason'))
            if fail_first_stop and not failed:
                failed.append(True)
                raise RuntimeError('the halt write failed')
            if row['state'] == 'STOPPING':
                raise lifecycle.IllegalTrigger('execution', 'STOPPING', 'stop')
            row['state'] = 'STOPPING'
        return {'decision': 'allow', 'reason': ''}
    m._do = do
    m._reload = lambda e: SimpleNamespace(**dict(vars(e), state=row['state']))
    e = _exe_state(str(tmp_path / 'work'))
    p = _ready(_pstate(exec_dir))
    p['adapter'].status = lambda handle: base.ProcStatus('running', None)
    p['halt_why'] = 'halted fail-closed: test'
    m._procs[e.id] = p
    return m, e, row, kills


def test_a_failed_halt_then_a_user_stop_still_kills_the_process(tmp_path, clock):
    m, e, row, kills = _watch_rig(tmp_path, clock, fail_first_stop=True)
    with pytest.raises(RuntimeError):
        m._watch(e, None, True)                          # the halt write fails
    row['state'] = 'STOPPING'                            # the user's or the e-stop's stop lands
    m._watch(e, None, True)
    assert kills == ['disarmed'], 'the kill must run although the halt meets a STOPPING row'
    assert m._procs[e.id]['halted'] is True


def test_a_halt_in_the_same_pass_does_not_send_a_second_stop_on_stale_state(tmp_path, clock):
    m, e, row, kills = _watch_rig(tmp_path, clock)
    m._watch(e, None, True)
    assert row['stops'] == ['stream_unreadable'], 'control used the state from before the halt'
    assert kills == ['disarmed']


# ── item 6: the unreadable ended record of a spawn that never confirmed (Q310) ──

def _run_until_ended(rig, eid, clock):
    """Reconcile every 60 s until the row ends (or 12 passes: past UNCONFIRMED_LOST_S)."""
    for _ in range(12):
        if rig.state(eid).state != 'INTENT':
            break
        rig.manager._reconcile_one(rig.state(eid), False)
        clock[0] += 60
    e = rig.state(eid)
    assert (e.state, e.exit_reason, e.charged) == ('ENDED_KILLED', 'lost', True), \
        'an unreadable ended record must reach LOST (charged) after the grace'


def test_a_persistently_unreadable_ended_record_reaches_lost_on_the_normal_path(x, db, clock):
    eid = _intent_with_marker(x)
    os.makedirs(ExecPaths(eid).ended)                    # a read of it raises OSError every pass
    _run_until_ended(Rig(db), eid, clock)


def test_a_persistently_unreadable_ended_record_reaches_lost_on_the_isolated_path(x, db, clock):
    eid = _intent_with_marker(x)
    os.makedirs(ExecPaths(eid).ended)
    rig = Rig(db)
    rig.manager._isolated = lambda e, iso: True          # the isolated branch of the same record
    _run_until_ended(rig, eid, clock)
