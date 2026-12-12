"""T-3421 F3 (r71 triage of T-2718): the fake harness reads the exit only from the
stream of THIS pid.

`archeus/harnesses/fake.py:36-39` (`_this_process`) folded the stream at the last
`started` whatever process that `started` belonged to. The stream is appended to by
every process of an execution, so a resumed process that died before it emitted its
own `started` was still given the events of the process before it — including that
process's `exit` event and its `result`. `status` (fake.py:144) and `collect_result`
(fake.py:182) both fold through it, so the manager saw a clean exit 0 (and the dead
process's summary) for a process that never reported itself, and the LOST grace —
an exit code of None — never applied.

The pid to match on comes from the agent itself: `fake_agent.py:180` emits
`{'type': 'started', 'pid': os.getpid(), ...}` before any other event of its own.
"""

import json

from archeus.harnesses import base
from archeus.harnesses.fake import FakeHarness, _this_process

PID_OLD = 111           # the process of the previous attempt
PID_NEW = 222           # the process this handle names, which may die before its `started`


def _handle(tmp_path, *events, ended=None):
    """A handle this harness never started: `status` takes the `ended` tombstone when
    it carries a code, and the stream fold otherwise. The pid is never consulted as a
    liveness check, because `create_time is None` short-circuits the alive test."""
    (tmp_path / 'stream.jsonl').write_text(''.join(json.dumps(e) + '\n' for e in events))
    if ended is not None:
        (tmp_path / 'ended').write_text(json.dumps(ended))
    return base.ProcessHandle('exe_1', PID_NEW, None, str(tmp_path))


# --- the fold itself -------------------------------------------------------------------------------

def test_the_fold_skips_every_event_of_a_process_whose_started_names_another_pid():
    """fake.py:38: the last `started` is pid 111, the handle is pid 222, so nothing is
    this process's and the fold is empty."""
    assert _this_process([{'type': 'started', 'pid': PID_OLD}, {'type': 'exit', 'code': 0}],
                         PID_NEW) == []


def test_the_fold_keeps_what_follows_the_started_of_the_handles_pid():
    """The positive half of the same line: the events the matching `started` wrote stay,
    and only the earlier process's events go — the `exit` event has no pid of its own
    and is kept by position, not by matching. The `started` line itself is part of the
    fold, as it is at base (fake.py:39, `events[last:]`): it is an event of this process.
    Only which `started` ends the fold changes here."""
    events = [{'type': 'started', 'pid': PID_OLD}, {'type': 'exit', 'code': 0},
              {'type': 'started', 'pid': PID_NEW}, {'type': 'result', 'summary': 'mine'},
              {'type': 'exit', 'code': 3}]
    assert _this_process(events, PID_NEW) == events[2:]
    assert _this_process(events, PID_OLD) == events[0:]


def test_the_fold_takes_the_last_started_of_that_pid_and_not_the_first():
    """fake.py:38 (`max`): a pid seen twice (a recycled pid, or an agent that restarted
    itself) still ends the fold at its LAST `started`."""
    events = [{'type': 'started', 'pid': PID_NEW}, {'type': 'exit', 'code': 5},
              {'type': 'started', 'pid': PID_NEW}, {'type': 'exit', 'code': 7}]
    assert _this_process(events, PID_NEW) == events[2:]


def test_a_stream_with_no_started_at_all_still_has_no_events_of_its_own():
    """The pin T-9350 F1 already held (`tests/test_fyq779_fake.py:8`), kept with the pid
    left out: an `exit` that no `started` of ours precedes is nobody's exit."""
    assert _this_process([{'type': 'exit', 'code': 0}]) == []
    assert _this_process([{'type': 'started', 'pid': PID_NEW}, {'type': 'exit', 'code': 0}],
                         PID_NEW) == [{'type': 'started', 'pid': PID_NEW},
                                      {'type': 'exit', 'code': 0}]


# --- status: the exit code ----------------------------------------------------------------------------

def test_a_process_that_died_before_its_own_started_is_not_given_the_previous_exit_code(tmp_path):
    """fake.py:144: the last `started` is the previous process's (pid 111) and the only
    `exit` in the stream is its code 0. The handle is pid 222 with no tombstone code, so
    at base this returned `exited` with code 0; it must return `exited` with None and let
    the LOST grace apply."""
    handle = _handle(tmp_path, {'type': 'started', 'pid': PID_OLD},
                     {'type': 'result', 'summary': 'previous process'},
                     {'type': 'exit', 'code': 0}, ended={'exit_code': None})
    st = FakeHarness().status(handle)
    assert (st.state, st.exit_code) == ('exited', None)


def test_the_exit_of_the_matching_pid_is_still_read_from_the_stream(tmp_path):
    """Control for the probe above: with the handle's pid the last to start, the stream's
    `exit` code is the answer (nothing else writes `ended` for a Core that did not start
    this process)."""
    handle = _handle(tmp_path, {'type': 'started', 'pid': PID_OLD}, {'type': 'exit', 'code': 0},
                     {'type': 'started', 'pid': PID_NEW}, {'type': 'exit', 'code': 3})
    assert FakeHarness().status(handle) == base.ProcStatus('exited', 3)


def test_the_tombstone_code_is_still_the_first_word(tmp_path):
    """fake.py:141-144: the pid filter only reaches the stream when `ended` has no code,
    so the previous process's code 0 in the stream is ignored either way."""
    handle = _handle(tmp_path, {'type': 'started', 'pid': PID_OLD}, {'type': 'exit', 'code': 0},
                     ended={'exit_code': 7})
    assert FakeHarness().status(handle) == base.ProcStatus('exited', 7)


# --- collect_result: the rest of the previous process's events ---------------------------------------

def test_the_result_of_the_previous_process_is_not_reported_as_this_ones(tmp_path):
    """fake.py:182: the same fold feeds the summary, the usage and the failure kind. A
    process that never emitted its own `started` reported nothing, so it has no summary,
    no usage and no failure — and no exit code, which is what makes the reason `error`
    rather than the `ok` a leaked code 0 would have produced."""
    handle = _handle(tmp_path, {'type': 'started', 'pid': PID_OLD},
                     {'type': 'result', 'summary': 'previous process',
                      'usage': {'tokens_in': 9, 'tokens_out': 9}},
                     {'type': 'limit'}, {'type': 'exit', 'code': 0},
                     ended={'exit_code': None})
    got = FakeHarness().collect_result(handle)
    assert (got.exit_code, got.exit_reason, got.reported_summary, got.usage_total) == \
        (None, 'error', '', False)
    assert got.usage == {} and got.failure is None


def test_our_own_result_is_still_collected(tmp_path):
    """Control: the matching pid's events are the ones the fold keeps, so the summary,
    the usage and the code all still arrive."""
    handle = _handle(tmp_path, {'type': 'started', 'pid': PID_OLD},
                     {'type': 'result', 'summary': 'previous process'},
                     {'type': 'exit', 'code': 0},
                     {'type': 'started', 'pid': PID_NEW},
                     {'type': 'result', 'summary': 'mine',
                      'usage': {'tokens_in': 4, 'tokens_out': 2}},
                     {'type': 'exit', 'code': 0})
    got = FakeHarness().collect_result(handle)
    assert (got.exit_code, got.exit_reason, got.reported_summary, got.usage_total) == \
        (0, 'ok', 'mine', True)
    assert got.usage == {'tokens_in': 4, 'tokens_out': 2}


def test_a_halt_of_the_previous_process_is_not_resumed_from(tmp_path):
    """fake.py:182 feeds the halted arm too: the previous process halted at step 3 and
    our process died before its own `started`, so there is no step of ours to hand back
    as `adapter_state` — at base the previous process's step came back and the resume
    would have restarted the scenario from there."""
    handle = _handle(tmp_path, {'type': 'started', 'pid': PID_OLD}, {'type': 'halted', 'at': 3},
                     {'type': 'exit', 'code': 0}, ended={'exit_code': None})
    got = FakeHarness().collect_result(handle)
    assert got.adapter_state is None and got.halted is False
