"""fyq1493 (Q155, owner 2026-12-11, option (3) both): an open tool call stops holding the idle
clock when Core itself denies or halts its request (the request names the call by tool and
input, not by id, so the open call with the same tool and input is closed), and in any case
after OPEN_CALL_HOLD_S seconds since it was seen. A call the restart replay reopens counts
its age from the replay.

The clock rules run on a manager built with __new__ (the fyq1485 style) and the monotonic
clock of the manager module is a fake, so the hour is a jump, not a wait.
"""

import json
from types import SimpleNamespace

import pytest

from archeus.core.application import executions as X
from archeus.core.execution import manager as manager_mod
from archeus.core.execution.manager import ExecutionManager
from archeus.harnesses import base

IDLE = 1200.0
HOUR = 3600.0


class Clock:
    def __init__(self):
        self.t = 1000.0

    def monotonic(self):
        return self.t


@pytest.fixture
def clock(monkeypatch):
    c = Clock()
    monkeypatch.setattr(manager_mod, 'time', SimpleNamespace(monotonic=c.monotonic))
    return c


class _Stream:
    """A tail source: each inspect() returns the next chunk of events."""

    def __init__(self, *chunks):
        self.chunks = list(chunks)

    def inspect(self, handle, offset=0):
        events, new = self.chunks.pop(0)
        return base.Snapshot(tuple(events), new)

    def status(self, handle):
        return base.ProcStatus('running')


def _rig(clock, size=100):
    """A manager with its tick collaborators stubbed; `m.calls` records the stop and answer
    commands, `m.responses` the answers Core gives."""
    m = ExecutionManager.__new__(ExecutionManager)
    m.node = SimpleNamespace(precompacted=lambda eid: False, git_branch=lambda wd: None,
                             git_remotes=lambda wd: {}, command_context=None,
                             respond=lambda eid, seq, req, decision, reason='': m.responses.append(
                                 (seq, decision)),
                             pending_requests=lambda eid: [])
    m.start_timeout, m.lost_after, m.grace_s = 60.0, 90.0, 10.0
    m.calls, m.responses, m.state_now, m.policy = [], [], 'RUNNING', None
    m._tail_budget = lambda e, p: False
    m._hooks = lambda e, p, d: False
    m._control = lambda e, mm, p, d: False
    m._progress = lambda e, p: None
    m._isolation_record = lambda eid: None
    m._isolated = lambda e, record: False
    m._reload = lambda e: SimpleNamespace(id=e.id, state=m.state_now)
    m._offset = lambda e: size
    m._do = lambda command, **kw: _answer(m, command, kw)
    p = ExecutionManager._fresh(_Stream(), base.ProcessHandle('exe_1', 4242, 7.0, '.'),
                                1, 0, None)
    m._procs = {'exe_1': p}
    e = SimpleNamespace(id='exe_1', state='RUNNING', account_id=None, workdir='.',
                        branch=None)
    return m, e, p


def _answer(m, command, kw):
    if command is X.serve_hook:
        return {'decision': 'deny', 'reason': 'not allowed'}
    m.calls.append((command, kw))


def _stops(m):
    return [kw for command, kw in m.calls if command is X.stop]


def _open(m, e, p, clock, name, tool_input, id_='tu_1'):
    """The tool line reaches the tail: the call is open from now."""
    p['adapter'] = _Stream(([{'type': 'tool', 'name': name, 'input': tool_input, 'id': id_}], 10))
    m._tail(e, p)


def _deny(m, e, p, name, tool_input, seq=1):
    """Core judges a hook request for this call and denies it (no tool_result follows)."""
    req = {'tool': name, 'input': tool_input, 'cwd': None, 'nonce': 'n%d' % seq, 'seq': seq}
    m.node.pending_requests = lambda eid: [(seq, req)]
    ExecutionManager._hooks(m, e, p, False)


def _read(path):
    return {'file_path': path}


# ── Core's own deny closes the call ─────────────────────────────────────────

def test_a_call_denied_by_core_with_no_result_line_does_not_hold_the_clock(clock):
    # fyq1556 row 6: the denial stops the hold but is not output, so it does not restart the
    # clock either: the quiet time runs from the last pass that held the call (t)
    m, e, p = _rig(clock)
    _open(m, e, p, clock, 'Read', _read('a.txt'))
    m._watch(e, None, False)                        # baseline while the call is open (t)
    t_held = clock.t
    clock.t += 5
    _deny(m, e, p, 'Read', _read('a.txt'))          # Core denies it: no tool_result will come
    assert 'tu_1' not in p['tools_open']
    m._watch(e, None, False)                        # baseline after the deny
    clock.t = t_held + IDLE - 1
    m._watch(e, None, False)
    assert _stops(m) == []
    clock.t += 1                                    # 20 min since the call was last held
    m._watch(e, None, False)
    assert [kw['stop_reason'] for kw in _stops(m)] == ['output_idle']


def test_a_deny_for_another_input_leaves_the_open_call_holding(clock):
    m, e, p = _rig(clock)
    _open(m, e, p, clock, 'Read', _read('a.txt'))
    clock.t += 5
    _deny(m, e, p, 'Read', _read('b.txt'))          # another call: a.txt is still open
    assert p['tools_open'] == {'tu_1'}
    m._watch(e, None, False)
    clock.t += IDLE + 5
    m._watch(e, None, False)
    assert _stops(m) == []


# ── the one-hour cap ────────────────────────────────────────────────────────

def test_an_open_call_holds_the_clock_for_fifty_nine_minutes(clock):
    m, e, p = _rig(clock)
    _open(m, e, p, clock, 'Read', _read('a.txt'))
    m._watch(e, None, False)
    clock.t += HOUR - 60                            # 59 min open
    m._watch(e, None, False)
    assert _stops(m) == []
    clock.t += IDLE                                 # the cap has not fired: 1140 s quiet at most
    m._watch(e, None, False)
    assert _stops(m) == []


def test_an_open_call_past_an_hour_stops_after_twenty_minutes_of_silence(clock):
    m, e, p = _rig(clock)
    _open(m, e, p, clock, 'Read', _read('a.txt'))
    m._watch(e, None, False)
    clock.t += HOUR + 1                             # 60+ min with no result: the cap releases it
    m._watch(e, None, False)                        # baseline once it is released
    assert _stops(m) == []
    clock.t += IDLE
    m._watch(e, None, False)
    assert [kw['stop_reason'] for kw in _stops(m)] == ['output_idle']


def test_a_call_reopened_by_the_replay_counts_its_age_from_the_replay(clock):
    m, e, p = _rig(clock)
    clock.t += 1000                                 # the process was adopted 1000 s earlier
    p['adapter'] = _Stream(([{'type': 'tool', 'name': 'Read', 'input': _read('a.txt'),
                              'id': 'tu_2'}], 10))
    m._replaying(p, 10)
    m._watch(e, None, False)                        # the replay reopens tu_2 now
    assert p['tools_open'] == {'tu_2'}
    clock.t += HOUR + 1                             # past the cap from the replay
    m._watch(e, None, False)
    clock.t += IDLE - 2                             # not yet 20 min quiet after the cap
    m._watch(e, None, False)
    assert _stops(m) == []
    clock.t += 2
    m._watch(e, None, False)
    assert [kw['stop_reason'] for kw in _stops(m)] == ['output_idle']
