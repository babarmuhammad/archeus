"""T-3472 (PROPOSED-543): the other half of the STARTING clock. A STARTING execution whose
process is alive (`adapter.status` says running) and has written nothing since the spawn had no
deadline at all: the only idle check in `ExecutionManager._watch` admitted RUNNING alone, and the
other way out of STARTING (the gone branch of `_watch`) is entered only when the process is NOT
running and ends in `X.lost`. A harness that starts a process and never emits a byte therefore
sat in STARTING forever, holding a pid, a workdir and an Execution row (fail-open).

The answer here is the RUNNING one: one `X.stop` with the reason `output_idle`, which routes
through STOPPING and kills the live process. `X.lost` is never used for it: LOST would leave a
LIVE process untracked, and docs/architecture/p11-design-gate.md §"STARTING→LOST" reserves that
transition for the gone process. The window is `start_timeout` (the owner's 60 s for STARTING),
not IDLE_OUTPUT_S, and STARTING reuses `_idle`, so its holds are inherited: an open tool call, a
restart replay and an unreadable stream all keep the clock held.

The end-to-end case of the card (a `Rig` execution whose fake agent emits nothing) is DROPPED:
the fake agent is a real child process and the manager's clock is a fake, so holding a real
STARTING process across a clock jump is exactly what the rules of this run forbid (no
subprocess, no real wall-clock wait). Cases 1-6 below are the card's 1-6, unhedged, on the rig
of tests/test_fyq1485_output_idle.py, whose preamble and helpers are copied rather than imported.
"""

import time
from types import SimpleNamespace

import pytest

from archeus.core.application import executions as X
from archeus.core.execution import manager as manager_mod
from archeus.core.execution.manager import ExecutionManager
from archeus.harnesses import base

IDLE = 1200.0                                       # Q143: the owner's 20 minutes (RUNNING)
GONE = 'the process is gone and left no readable exit'


class Clock:
    def __init__(self):
        self.t = 1000.0

    def monotonic(self):
        return self.t


@pytest.fixture
def clock(monkeypatch):
    c = Clock()
    monkeypatch.setattr(manager_mod, 'time', SimpleNamespace(monotonic=c.monotonic,
                                                             time=time.time))
    return c


class _Adapter:
    def __init__(self, status):
        self._status = status

    def status(self, handle):
        return self._status


def _watch_rig(clock, size, state='RUNNING'):
    """A manager whose tick collaborators are stubs and whose stream size is `size()`."""
    m = ExecutionManager.__new__(ExecutionManager)
    m.node = SimpleNamespace(precompacted=lambda eid: False)
    m.start_timeout, m.lost_after, m.grace_s = 60.0, 90.0, 10.0
    m.calls, m.state_now = [], state
    m._tail_budget = lambda e, p: False
    m._hooks = lambda e, p, d: False
    m._control = lambda e, mm, p, d: False
    m._reload = lambda e: SimpleNamespace(id=e.id, state=m.state_now)
    m._offset = lambda e: size()
    m._do = lambda command, **kw: m.calls.append((command, kw))
    p = ExecutionManager._fresh(_Adapter(base.ProcStatus('running')),
                                base.ProcessHandle('exe_1', 4242, 7.0, '.'), 1, 0, None)
    m._procs = {'exe_1': p}
    e = SimpleNamespace(id='exe_1', state=state)
    return m, e, p


def _stops(m):
    return [kw for command, kw in m.calls if command is X.stop]


def _lost(m):
    return [kw for command, kw in m.calls if command is X.lost]


# ── (1) the defect: an alive, silent STARTING execution is never stopped ─────

def test_a_starting_execution_silent_past_start_timeout_is_stopped_as_output_idle(clock):
    m, e, p = _watch_rig(clock, lambda: 100, state='STARTING')
    m._watch(e, None, False)                        # the first sample: the baseline only
    clock.t += m.start_timeout + 1                  # alive, and not one byte since the spawn
    m._watch(e, None, False)
    assert [kw['stop_reason'] for kw in _stops(m)] == ['output_idle']
    assert _stops(m)[0]['reason'] == 'no output for %d s' % int(m.start_timeout)


# ── (2) the window is honest: within start_timeout nothing is stopped ───────

def test_a_starting_execution_within_start_timeout_is_left_alone(clock):
    m, e, p = _watch_rig(clock, lambda: 100, state='STARTING')
    m._watch(e, None, False)                        # the baseline
    clock.t += m.start_timeout - 1                  # still inside the start window
    m._watch(e, None, False)
    assert _stops(m) == [] and _lost(m) == []


# ── (3) growth is the answer: a growing stream keeps it alive ───────────────

def test_a_growing_stream_keeps_a_starting_execution_alive(clock):
    reading = {'size': 100}
    m, e, p = _watch_rig(clock, lambda: reading['size'], state='STARTING')
    m._watch(e, None, False)                        # baseline at 100
    for size in (150, 200):
        reading['size'] = size
        clock.t += 30                               # 60 s in all: past start_timeout,
        m._watch(e, None, False)                    # but the stream grew at every sample
    assert _stops(m) == [] and p['advanced'] == clock.t
    clock.t += m.start_timeout + 1                   # the hold is not immunity: silence still ends
    m._watch(e, None, False)
    assert [kw['stop_reason'] for kw in _stops(m)] == ['output_idle']


# ── (4) the holds of `_idle` are inherited, not reinvented ──────────────────

def test_an_open_tool_call_holds_the_starting_clock_too(clock):
    m, e, p = _watch_rig(clock, lambda: 100, state='STARTING')
    m._watch(e, None, False)                        # baseline
    p['tools_open'] = {'tu_1'}                      # a call with no result line yet
    p['tools_ready'] = True                         # the holds come from _idle, unchanged
    clock.t += m.start_timeout + 1
    m._watch(e, None, False)
    assert _stops(m) == [] and _lost(m) == []
    p['tools_open'] = set()                         # its result arrives: the clock runs again
    clock.t += m.start_timeout + 1
    m._watch(e, None, False)
    assert [kw['stop_reason'] for kw in _stops(m)] == ['output_idle']


# ── (5) the alive case never borrows the gone case's answer ─────────────────

def test_no_starting_stop_is_reported_as_a_gone_process(clock):
    m, e, p = _watch_rig(clock, lambda: 100, state='STARTING')
    m._watch(e, None, False)
    clock.t += m.start_timeout + 1
    m._watch(e, None, False)
    assert _lost(m) == [] and 'gone_since' not in p
    assert [command for command, _ in m.calls] == [X.stop]
    assert all(kw.get('reason') != GONE for _, kw in m.calls)


# ── (6) the gate did not widen past STARTING + RUNNING ──────────────────────

@pytest.mark.parametrize('state', ['PAUSING', 'STOPPING', 'HANDING_OFF',
                                   'AWAITING_APPROVAL', 'PAUSED'])
def test_a_process_in_a_flagged_state_is_still_never_idled(clock, state):
    """The list of tests/test_fyq1485_output_idle.py:225-237 plus the two waits that reach
    `_watch` with a live process: fyq1556 row 2 (a wait is not quiet time) still holds for
    every state that is neither STARTING nor RUNNING."""
    m, e, p = _watch_rig(clock, lambda: 100, state=state)
    m._watch(e, None, False)
    clock.t += m.start_timeout + 1
    m._watch(e, None, False)
    clock.t += IDLE                                  # past the RUNNING window too
    m._watch(e, None, False)
    assert _stops(m) == [] and _lost(m) == []
