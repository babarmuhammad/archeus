"""fyq695 (T-2512 #3): a progress report refused by an already-ended row must not block X.lost."""

import time
from types import SimpleNamespace

from archeus.core.application import executions as X
from archeus.core.execution import manager as manager_mod
from archeus.core.execution.manager import ExecutionManager
from archeus.harnesses import base


class _Adapter:
    def status(self, handle):
        return base.ProcStatus('exited', None)


def test_lost_still_tombstones_when_the_row_ended_before_the_progress_report(monkeypatch):
    clock = SimpleNamespace(t=1000.0)
    monkeypatch.setattr(manager_mod, 'time',
                        SimpleNamespace(monotonic=lambda: clock.t, time=time.time))
    events = []
    m = ExecutionManager.__new__(ExecutionManager)
    m.lost_after, m.start_timeout, m._noted = 90.0, 60.0, set()
    m.node = SimpleNamespace(precompacted=lambda eid: False)
    e = SimpleNamespace(id='exe_1', state='RUNNING', process_seq=1, isolated=False,
                        usage=None, stream_offset=0, stop_reason=None, account_id=None)
    p = {'adapter': _Adapter(), 'handle': base.ProcessHandle('exe_1', 4242, 7.0, '.'),
         'context': None, 'offset': 0, 'pressure': None, 'seq': 1}
    m._procs = {'exe_1': p}
    m._unconfirmed_since = {}
    m._tail = lambda e, p: False
    m._hooks = lambda e, p, disarmed: False
    m._control = lambda e, m_, p, disarmed: False
    m._tombstone = lambda e: events.append(('tombstone', e.id))
    m._do = lambda command, **kw: events.append(('do', command))

    def refused(e, p):
        raise RuntimeError('row already ended')

    m._progress = refused
    m._watch(e, None, False)
    clock.t += 90
    assert m._watch(e, None, False) is True
    assert events[0] == ('tombstone', 'exe_1')
    assert events[1] == ('do', X.lost)
