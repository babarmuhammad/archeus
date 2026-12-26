"""fyq1556 (P24, Qwen T-2753 rows 2, 5, 6, 9, 10): rules of an open tool call and of the idle
clock. Row 2: time spent waiting for approval is not quiet time, so the first RUNNING pass after
an hour of AWAITING_APPROVAL does not stop a live execution. Row 5: a second judgement of an
answered request (halt, already answered) does not close the call the first answer allowed.
Row 6: a denial does not restart the idle clock, so denied retries are not output. Row 9: a
denial that names no open call is logged at debug. Row 10: an expired call without a stored
window counts from the moment it was seen.

The rig and the fake monotonic clock are the fyq1493 ones (they drive open tool lines)."""

import logging

from archeus.core.application import executions as X
from archeus.core.execution import manager as manager_mod
from archeus.core.execution.manager import ExecutionManager
from test_fyq1493_open_call_bounds import (  # noqa: F401  (clock fixture comes with the import)
    HOUR, IDLE, _deny, _open, _read, _rig, _stops, clock)


def test_an_approval_after_an_hour_does_not_stop_the_live_execution(clock):
    # Row 2: the call waits for approval over an hour; the first RUNNING pass must not stop
    m, e, p = _rig(clock)
    _open(m, e, p, clock, 'Read', _read('a.txt'))
    m._watch(e, None, False)
    clock.t += HOUR + 100
    e.state = 'AWAITING_APPROVAL'
    m._watch(e, None, False)
    e.state = 'RUNNING'
    m._watch(e, None, False)
    assert _stops(m) == []
    clock.t += IDLE - 1                            # quiet since the re-entry, not yet a stop
    m._watch(e, None, False)
    assert _stops(m) == []


def test_a_second_judgement_of_an_answered_request_does_not_close_a_live_call(clock):
    # Row 5: request 1 is allowed (call tu_1 runs); the same seq is halted as already answered
    m, e, p = _rig(clock)
    _open(m, e, p, clock, 'Read', _read('a.txt'))
    judged = iter([{'decision': 'allow', 'reason': ''},
                   {'decision': 'halt', 'reason': 'request 1 was already answered',
                    'call_runs': True}])

    def do(command, **kw):
        if command is X.serve_hook:
            return next(judged)
        m.calls.append((command, kw))
    m._do = do
    req = {'tool': 'Read', 'input': _read('a.txt'), 'cwd': None, 'nonce': 'n1', 'seq': 1,
           'tool_use_id': 'tu_1'}
    m.node.pending_requests = lambda eid: [(1, req)]
    ExecutionManager._hooks(m, e, p, False)
    ExecutionManager._hooks(m, e, p, False)
    assert 'tu_1' in p['tools_open'], 'the second judgement closed the call that was allowed'


def test_a_denied_call_retried_without_output_is_idle_stopped(clock):
    # Row 6: each denial closed its call and restarted the clock, so retries never stopped it
    m, e, p = _rig(clock)
    m._watch(e, None, False)                       # baseline: the last real output is here
    for i in range(4):
        _open(m, e, p, clock, 'Read', _read('a.txt'), id_='tu_%d' % i)
        _deny(m, e, p, 'Read', _read('a.txt'), seq=i + 1)
        m.node.pending_requests = lambda eid: []   # the request is answered once, not every pass
        m._watch(e, None, False)
        clock.t += 19 * 60
        m._watch(e, None, False)
    stops = [kw['stop_reason'] for kw in _stops(m)]
    assert stops and set(stops) == {'output_idle'}, 'denials kept the execution alive'


def test_a_denial_naming_no_open_call_is_logged_at_debug(clock, caplog):
    # Row 9: the no-match path was silent
    m, e, p = _rig(clock)
    caplog.set_level(logging.DEBUG, logger='archeus.execution')
    _deny(m, e, p, 'Read', _read('never-opened.txt'))
    debug = [r for r in caplog.records if r.name == 'archeus.execution'
             and r.levelno == logging.DEBUG]
    assert debug, 'a denial with no open call left no trace'
    assert 'never-opened.txt' not in debug[0].getMessage(), 'the log must not carry the input'


def test_an_expired_call_without_a_stored_window_counts_from_its_seen_time(clock):
    # Row 10: p.get('advanced', now) gave a window that starts at the expiry, not the sighting
    seen = clock.t - HOUR - 1
    call = manager_mod._call_key('Read', _read('a.txt'))
    p = {'open_calls': {'tu_1': (seen, call)}, 'tools_open': {'tu_1'}}
    ExecutionManager._expire_calls(p, clock.t)
    assert p['advanced'] == seen + HOUR
