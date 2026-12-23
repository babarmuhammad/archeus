"""fyq1633 F1: a gone process whose exit is observed but whose stream cannot be read is not
retried forever. Design p11 §15.4: an observed exit is collected; nothing collectable within
`lost_after` (90 s) ends the execution, and an observed exit is kept rather than turned into LOST.

The manager is built with `__new__`, as in tests/test_fyq656_f2_missing_process.py; the collect
stub calls the adapter's collect_result the way the real _collect does.
"""

import time
from types import SimpleNamespace

from archeus.core.execution import manager as manager_mod
from archeus.core.execution.manager import ExecutionManager
from archeus.harnesses import base


class Clock:
    def __init__(self):
        self.t = 1000.0

    def monotonic(self):
        return self.t


class UnreadableAdapter:
    def status(self, handle):
        return base.ProcStatus('exited', 0)

    def collect_result(self, handle):
        raise PermissionError(13, 'stream.jsonl is locked')


def _mgr(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(manager_mod, 'time',
                        SimpleNamespace(monotonic=clock.monotonic, time=time.time))
    events = []
    m = ExecutionManager.__new__(ExecutionManager)
    m.lost_after, m.start_timeout = 90.0, 60.0
    m._noted = set()
    m.node = SimpleNamespace(precompacted=lambda eid: False, kill=lambda *a, **k: 'killed')
    e = SimpleNamespace(id='exe_1', state='RUNNING', process_seq=1, isolated=False,
                        usage=None, stream_offset=0, stop_reason=None, account_id=None)
    p = {'adapter': UnreadableAdapter(), 'handle': base.ProcessHandle('exe_1', 4242, 7.0, '.'),
         'context': None, 'offset': 0, 'pressure': None, 'seq': 1}
    m._procs = {'exe_1': p}
    m._unconfirmed_since = {}
    m._tail = lambda e, p: False
    m._hooks = lambda e, p, disarmed: False
    m._control = lambda e, m_, p, disarmed: False
    m._progress = lambda e, p: None

    def collect(e, p, st, budget_left=True):
        if p.get('no_output'):
            events.append(('collect_no_output', st.exit_code))
            return
        p['adapter'].collect_result(p['handle'])
        events.append(('collect', st.exit_code))

    m._collect = collect
    m._tombstone = lambda e: events.append(('tombstone', e.id))
    m._do = lambda command, **kw: events.append(('do', command, kw))
    m.events, m.clock = events, clock
    return m, e


def test_an_unreadable_stream_with_an_observed_exit_is_retried_within_the_grace(monkeypatch):
    # red on base: the PermissionError from collect_result escapes _watch on every tick
    m, e = _mgr(monkeypatch)
    assert m._watch(e, None, False) is True
    m.clock.t += 89
    assert m._watch(e, None, False) is True
    assert m.events == []


def test_an_unreadable_stream_past_the_grace_ends_on_the_observed_exit(monkeypatch):
    # red on base: nothing ends the execution; green: the observed exit 0 is kept, output-less
    m, e = _mgr(monkeypatch)
    m._watch(e, None, False)
    m.clock.t += 90
    assert m._watch(e, None, False) is True
    assert m.events == [('collect_no_output', 0)]


# ── fyq1733 (Codex designr104 #1): the same rule after a restart of Core ──

def test_a_gone_process_with_an_unreadable_stream_ends_after_the_grace_too(monkeypatch):
    m, e = _mgr(monkeypatch)
    p = m._procs.pop('exe_1')
    e.context = None
    m._fresh = lambda *a: dict(p)
    m._replaying = lambda p, offset: None
    assert m._collect_gone(e, p['adapter'], p['handle']) is True
    assert m.events == [] and 'exe_1' in m._procs      # retried by _watch, on its clock
    m._watch(e, None, False)
    m.clock.t += 90
    assert m._watch(e, None, False) is True
    assert m.events == [('collect_no_output', 0)]
