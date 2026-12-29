"""P24 fyq984 (Codex execution6 #1): an unreadable execution stream must not stop the
control and liveness checks of a live process. The stream read raises PermissionError;
the pass must still time out a PAUSING execution and kill a STOPPING one past its grace.

The manager is built with __new__ and only what _watch reads, as in test_gaps15.
"""

import time
from types import SimpleNamespace

from archeus.core.application import executions as X
from archeus.core.execution.manager import ExecutionManager


class Adapter:
    def inspect(self, handle, offset):
        raise PermissionError(13, 'Permission denied', 'stream.jsonl')

    def status(self, handle):
        return SimpleNamespace(state='running', exit_code=None)


def _mgr(events, e):
    m = ExecutionManager.__new__(ExecutionManager)
    m.grace_s, m.pause_timeout = 10.0, 120.0
    m._procs = {}
    m._noted = set()
    m.node = SimpleNamespace(
        set_flag=lambda xid, flag: events.append(('flag', flag)),
        kill=lambda adapter, handle, reason=None: events.append(('kill', reason)),
        precompacted=lambda xid: False,
        pending_requests=lambda xid: [])
    m._do = lambda command, **kw: events.append(('do', command, kw))
    m._reload = lambda row: row
    return m


def _e(state, stop_reason=None):
    return SimpleNamespace(id='exe_1', state=state, stop_reason=stop_reason, account_id=None,
                           process_seq=1, workdir=None, branch=None, mission_id='mis_1',
                           stream_offset=0, plan_id=None)


def _p(since_ago):
    p = ExecutionManager._fresh(Adapter(), object(), 1, 0, None)
    p['since'] = time.monotonic() - since_ago
    return p


def test_a_pausing_execution_times_out_even_when_its_stream_is_unreadable():
    events = []
    e = _e('PAUSING')
    m = _mgr(events, e)
    m._procs = {e.id: _p(since_ago=200.0)}
    m._watch(e, SimpleNamespace(id='mis_1', state='PAUSED'), False)
    assert any(ev[0] == 'do' and ev[1] is X.pause_timed_out for ev in events), events


def test_a_stopping_execution_is_killed_past_its_grace_even_when_its_stream_is_unreadable():
    events = []
    e = _e('STOPPING', stop_reason='cancel')
    m = _mgr(events, e)
    m._procs = {e.id: _p(since_ago=60.0)}
    m._watch(e, SimpleNamespace(id='mis_1', state='CANCELLED'), False)
    assert ('kill', 'cancel') in events, events
