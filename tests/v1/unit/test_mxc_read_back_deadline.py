# ruff: noqa: F811  (the imported wire fixtures are taken as arguments)
"""Owner answer 404 (revised): the read-back gets a cooperative deadline. A reader that
takes `deadline` is told it; the read stops between its steps once the bound passed,
and the cancel is then reported unconfirmed. No thread, no preemption."""

from types import SimpleNamespace

from archeus.node import mxc_cancel as cancel_mod
from archeus.node import mxc_ledger

from .test_mxc_wire import args, native_parts, wire  # noqa: F401

EXECUTION = SimpleNamespace(id='exec-404')


class Recorder:
    def __init__(self):
        self.writes = []
        self.facts = None

    def __call__(self, execution, verdict, facts):
        if verdict is None:
            return None
        self.writes.append(verdict)
        self.facts = facts
        return verdict


def cancel_with(read, now):
    def ok(execution):
        return None

    recorder = Recorder()
    verdict = cancel_mod.cancel(EXECUTION, ok, ok, lambda execution, deadline: True, read,
                                recorder, clock=lambda: now[0], wait_s=5.0)
    return verdict, recorder.facts


def test_a_read_back_that_runs_past_the_deadline_between_its_steps_is_unconfirmed():
    now, steps = [0.0], []

    def read(execution, deadline):
        steps.append('disposal')
        now[0] = 6.0                       # the first step is slow
        if now[0] >= deadline:
            return None                    # the second step is skipped: incomplete
        steps.append('reader')
        return ()

    verdict, facts = cancel_with(read, now)
    assert verdict == cancel_mod.QUARANTINE_UNVERIFIED
    assert steps == ['disposal']
    assert facts['read_back'] == 'timed_out'
    assert facts['faults'] == {'read_back': 'timed_out'}


def test_a_fast_read_back_that_is_handed_the_deadline_confirms_the_cancel():
    now, got = [0.0], []

    def read(execution, deadline):
        got.append(deadline)
        return ()

    verdict, facts = cancel_with(read, now)
    assert verdict == cancel_mod.DISPOSED_VERIFIED
    assert got == [5.0]
    assert facts['read_back'] == 'absent'


def test_a_read_back_without_a_deadline_parameter_is_called_with_the_execution_alone():
    now, calls = [0.0], []

    def read(execution):
        calls.append(execution)
        return ()

    verdict, _ = cancel_with(read, now)
    assert verdict == cancel_mod.DISPOSED_VERIFIED
    assert calls == [EXECUTION]


def test_the_local_read_back_skips_the_reader_once_the_disposal_ran_past_the_deadline(wire):
    h = wire(disposal=None)
    h.launch.start(job=h.job)
    now, seen = [0.0], []

    def disposal(owner):
        seen.append('disposal')
        now[0] = 6.0

    def reader(journal, owner, deadline=None):
        seen.append('reader')
        return True

    h.launch.disposal, h.launch.resource_reader = disposal, reader
    h.launch.clock = lambda: now[0]
    h.launch._quiescent = True
    assert h.launch._read_back_step(h.launch.execution_id, 5.0) is None
    assert seen == ['disposal']


def test_the_local_read_back_hands_the_deadline_to_a_reader_that_takes_it(wire):
    h = wire()
    h.launch.start(job=h.job)
    got = []

    def reader(journal, owner, deadline=None):
        got.append(deadline)
        return True

    h.launch.resource_reader = reader
    h.launch.clock = lambda: 0.0
    assert h.launch._read_back_step(h.launch.execution_id, 5.0) is True
    assert got == [5.0]


def test_disposal_never_runs_when_the_job_is_not_proven_quiescent(wire):
    """Disposal may touch resources a live process still holds: it runs only after
    proven quiescence. The read-only reader still runs, and the end stays unclean."""
    seen = []
    h = wire(counts=[3], disposal=lambda owner: seen.append('disposal'),
             reader=lambda execution_id, owner: seen.append('reader') or True)
    h.launch.start(job=h.job)
    assert h.launch.wait() == 0
    assert seen == ['reader']
    assert h.launch.end_state['state'] == mxc_ledger.DEAD_UNVERIFIED
    assert 'not zero' in h.launch.end_state['quiescence']


def test_disposal_runs_before_the_reader_once_the_job_is_proven_quiescent(wire):
    seen = []
    h = wire(counts=[0], disposal=lambda owner: seen.append('disposal'),
             reader=lambda execution_id, owner: seen.append('reader') or True)
    h.launch.start(job=h.job)
    assert h.launch.wait() == 0
    assert seen == ['disposal', 'reader']
    assert h.launch.end_state['state'] == mxc_ledger.DEAD_CLEAN
