"""fyq656 F2: a live process that is gone with no readable exit is not collected as a failure at
once. Design p11 §15.4: gone without an observed exit -> the exit is collected; nothing
collectable within `lost_after` (90 s) -> heartbeat_missing -> LOST. The STARTING deadline is
`start_timeout` (60 s, p11 §4 table, states.py STARTING -> LOST). A vanished process is never
success.

The manager is built with `__new__`; the tick's collaborators (tail, hooks, control) are
stubbed, the adapter reports a gone process, and the monotonic clock is a fake.
"""

import time
from types import SimpleNamespace

from archeus.core.application import executions as X
from archeus.core.execution import manager as manager_mod
from archeus.core.execution.manager import ExecutionManager
from archeus.harnesses import base


class Clock:
    def __init__(self):
        self.t = 1000.0

    def monotonic(self):
        return self.t


class Adapter:
    def __init__(self, status):
        self._status = status

    def status(self, handle):
        return self._status


def _mgr(monkeypatch, status, state='RUNNING', lost_after=90.0, start_timeout=60.0):
    clock = Clock()
    monkeypatch.setattr(manager_mod, 'time',
                        SimpleNamespace(monotonic=clock.monotonic, time=time.time))
    events = []
    m = ExecutionManager.__new__(ExecutionManager)
    m.lost_after, m.start_timeout = lost_after, start_timeout
    m._noted = set()
    m.node = SimpleNamespace(precompacted=lambda eid: False,
                             kill=lambda *a, **k: events.append(('kill',)) or 'killed')
    e = SimpleNamespace(id='exe_1', state=state, process_seq=1, isolated=False,
                        usage=None, stream_offset=0, stop_reason=None, account_id=None)
    p = {'adapter': Adapter(status), 'handle': base.ProcessHandle('exe_1', 4242, 7.0, '.'),
         'context': None, 'offset': 0, 'pressure': None, 'seq': 1}
    m._procs = {'exe_1': p}
    m._unconfirmed_since = {}
    m._tail = lambda e, p: False
    m._hooks = lambda e, p, disarmed: False
    m._control = lambda e, m_, p, disarmed: False
    m._progress = lambda e, p: None
    m._collect = lambda e, p, st, budget_left=True: events.append(('collect', st.exit_code))
    m._tombstone = lambda e: events.append(('tombstone', e.id))
    m._do = lambda command, **kw: events.append(('do', command, kw))
    m.events, m.clock = events, clock
    return m, e


GONE = base.ProcStatus('exited', None)


def test_a_gone_process_with_no_exit_is_not_collected_as_failure_within_the_grace(monkeypatch):
    # p11 §15.4: a RUNNING process gone with no readable exit gets the 90 s collection grace
    m, e = _mgr(monkeypatch, GONE)
    assert m._watch(e, None, False) is True
    m.clock.t += 89
    assert m._watch(e, None, False) is True
    assert m.events == []


def test_a_gone_process_with_no_exit_is_lost_once_the_grace_has_passed(monkeypatch):
    m, e = _mgr(monkeypatch, GONE)
    m._watch(e, None, False)
    m.clock.t += 90
    assert m._watch(e, None, False) is True
    assert m.events[0] == ('tombstone', 'exe_1')
    assert m.events[1][0] == 'do' and m.events[1][1] is X.lost
    assert not any(ev[0] == 'collect' for ev in m.events)


def test_a_retried_exit_that_appears_during_the_grace_is_collected(monkeypatch):
    # the exit is retried each tick: once readable it is collected, not LOST
    m, e = _mgr(monkeypatch, GONE)
    m._watch(e, None, False)
    m._procs['exe_1']['adapter'] = Adapter(base.ProcStatus('exited', 0))
    m.clock.t += 10
    m._watch(e, None, False)
    assert m.events == [('collect', 0)]


def test_a_gone_process_with_a_readable_exit_is_collected_at_once(monkeypatch):
    # guard: an observed exit keeps the existing immediate collection
    m, e = _mgr(monkeypatch, base.ProcStatus('exited', 1))
    m._watch(e, None, False)
    assert m.events == [('collect', 1)]


def test_a_starting_process_gone_with_no_exit_waits_for_start_timeout(monkeypatch):
    # states.py STARTING -> LOST start_timeout, 60 s
    m, e = _mgr(monkeypatch, GONE, state='STARTING')
    m._watch(e, None, False)
    m.clock.t += 59
    m._watch(e, None, False)
    assert m.events == []
    m.clock.t += 1
    m._watch(e, None, False)
    assert m.events[1] == ('do', X.lost, {
        'execution_id': 'exe_1', 'reason': m.events[1][2]['reason']})
