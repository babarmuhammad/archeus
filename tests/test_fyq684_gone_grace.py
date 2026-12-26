"""fyq684: the no-exit grace of a watched process is measured from one continuous gap."""
from archeus.harnesses import base

from test_fyq656_f2_missing_process import GONE, Adapter, _mgr


def test_a_running_tick_resets_the_grace_for_the_next_gap(monkeypatch):
    m, e = _mgr(monkeypatch, GONE)
    m._watch(e, None, False)                                  # one unreadable tick arms it
    m._procs['exe_1']['adapter'] = Adapter(base.ProcStatus('running', None))
    m.clock.t += 3600
    m._watch(e, None, False)                                  # the process is seen running again
    m._procs['exe_1']['adapter'] = Adapter(GONE)
    m.clock.t += 1
    m._watch(e, None, False)                                  # a new gap gets its full grace
    assert m.events == []


def test_a_lost_end_flushes_the_output_read_so_far_first(monkeypatch):
    m, e = _mgr(monkeypatch, GONE)
    m._progress = lambda e, p: m.events.append(('progress',))
    m._watch(e, None, False)
    m.clock.t += 90
    m._watch(e, None, False)
    assert m.events.index(('progress',)) < m.events.index(('tombstone', 'exe_1'))
