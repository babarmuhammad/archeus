"""T-3473 (PROPOSED-543, the stream-idle finding, T-2749 review note #4): a stream that
cannot be read because it is GONE is not silence either.

`_offset` answers 0 for a missing file (the first sample of a stream that never existed must
stay a baseline of 0), and `_idle` compared only growth: a size that SHRINKS (0 after 400 KiB,
or 900 after 4000) neither refreshed `p['advanced']` nor lowered `p['size']`, so the vanished
stream aged the clock and `_watch` stopped a live, working execution as the CHARGED
`output_idle` — the run was killed and billed for an idle it did not have, and the reason
blamed the run for the missing file.

The clock rules run on a manager built with __new__ (the fyq1485 style, copied and never
imported) and the monotonic clock of the manager module is a fake, so the window is a jump,
not a wait. `_offset` is monkeypatched by the rig: no stream file is read or written.
"""

import logging
import time
from types import SimpleNamespace

import pytest

from archeus.core.application import executions as X
from archeus.core.execution import manager as manager_mod
from archeus.core.execution.manager import ExecutionManager
from archeus.harnesses import base

IDLE = 1200.0                                       # Q143: the owner's 20 minutes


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


def _sizes(values):
    """The stream size to report on each pass: one reading per pass, the last one kept."""
    seen = {'n': 0}

    def size():
        v = values[min(seen['n'], len(values) - 1)]
        seen['n'] += 1
        return v

    return size


# ── a vanished or truncated stream is not silence ────────────────────────────

def test_a_stream_that_vanishes_is_not_silence(clock):
    """100, 100, then the file is gone and reads 0: the clock holds for a bounded time, nothing is
    stopped inside that window, and `advanced` is refreshed on each shrunk pass. Owner Q360: once
    the stream has been shrunk for IDLE_OUTPUT_S the stop is reported, as the unreadable arm does."""
    m, e, p = _watch_rig(clock, _sizes([100, 100, 0, 0, 0]))
    m._watch(e, None, False)                        # first sample: baseline at 100
    assert p['size'] == 100
    clock.t += IDLE - 1                             # silent, but still inside the window
    m._watch(e, None, False)                        # same size: the clock keeps running
    assert _stops(m) == []
    clock.t += 1                                    # the stream has gone: the hold starts
    m._watch(e, None, False)                        # a missing file reads 0
    assert _stops(m) == []                          # the red pin: no output_idle for a gone file
    assert p['advanced'] == clock.t                 # the hold restarts the clock at this pass
    clock.t += IDLE - 1                             # still gone, inside the bounded hold
    m._watch(e, None, False)
    assert _stops(m) == []
    clock.t += 1                                    # still gone after IDLE_OUTPUT_S of shrink passes
    m._watch(e, None, False)
    assert [kw['stop_reason'] for kw in _stops(m)] == ['output_idle']


def test_a_truncated_stream_is_not_silence(clock):
    """A shrink of any kind holds the clock: 900 after 4000 is not twenty quiet minutes."""
    m, e, p = _watch_rig(clock, _sizes([4000, 900]))
    m._watch(e, None, False)                        # first sample: baseline at 4000
    clock.t += IDLE + 1                             # past the window when it was cut down
    m._watch(e, None, False)
    assert _stops(m) == []
    assert p['advanced'] == clock.t


def test_the_shrink_is_written_down_rather_than_swallowed(clock, caplog):
    """The hold is never silent: one WARNING names the execution and both sizes."""
    m, e, p = _watch_rig(clock, _sizes([4000, 900]))
    with caplog.at_level(logging.WARNING):
        m._watch(e, None, False)                    # baseline at 4000
        clock.t += IDLE + 1
        m._watch(e, None, False)                    # 900: the shrink is logged, the clock holds
    lines = [r.getMessage() for r in caplog.records if 'the stream shrank' in r.getMessage()]
    assert len(lines) == 1, 'the hold must be written down exactly once: %r' % (lines,)
    assert 'exe_1' in lines[0] and '4000' in lines[0] and '900' in lines[0]
    assert [r.levelno for r in caplog.records if 'the stream shrank' in r.getMessage()] == [
        logging.WARNING]
    assert _stops(m) == []


def test_a_shrink_never_lowers_the_recorded_size(clock):
    """The baseline is a high-water mark: the shrink does not quietly reset it to a smaller
    truth, so the next real growth (4100) is still growth against 4000."""
    m, e, p = _watch_rig(clock, _sizes([4000, 900, 900, 4100]))
    m._watch(e, None, False)                        # baseline at 4000
    clock.t += IDLE + 1
    m._watch(e, None, False)                        # truncated to 900: held, not believed
    assert p['size'] == 4000
    clock.t += 100                                  # still at 900, inside the bounded hold
    m._watch(e, None, False)
    assert _stops(m) == [] and p['size'] == 4000
    clock.t += IDLE + 1
    m._watch(e, None, False)                        # 4100: growth against the true baseline
    assert _stops(m) == []
    assert p['size'] == 4100 and p['advanced'] == clock.t


# ── what the fix must not disturb ───────────────────────────────────────────

def test_the_first_sample_of_a_stream_that_never_existed_is_still_a_baseline(clock):
    """A stream that never existed reads 0 (fyq1485:206-213): 0 is a baseline, not a shrink,
    so the fix may not 'solve' the shrink by refusing size 0."""
    m, e, p = _watch_rig(clock, _sizes([0]))
    clock.t += IDLE + 100
    m._watch(e, None, False)
    assert p['size'] == 0 and _stops(m) == []


def test_growth_still_restarts_the_clock(clock):
    m, e, p = _watch_rig(clock, _sizes([100, 150]))
    m._watch(e, None, False)                        # baseline at 100
    clock.t += IDLE + 1                             # the window has passed while it grew
    m._watch(e, None, False)                        # 150: growth, the clock restarts here
    assert p['size'] == 150 and p['advanced'] == clock.t and _stops(m) == []
    clock.t += IDLE - 1                             # 1199 s of quiet since that growth
    m._watch(e, None, False)
    assert _stops(m) == []


def test_an_unchanged_size_still_ages_out(clock):
    """The control: the RUNNING rule this file does not change still fires."""
    m, e, p = _watch_rig(clock, _sizes([100]))
    m._watch(e, None, False)                        # baseline at 100
    clock.t += IDLE + 1
    m._watch(e, None, False)
    assert [kw['stop_reason'] for kw in _stops(m)] == ['output_idle']
