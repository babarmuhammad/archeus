"""T-3302: mxc_cancel read_back runs when the deadline has already elapsed.

Source slice: archeus/node/mxc_cancel.py 31-132, the cancel() function: the
deadline computed at :102, wait_quiescent called at :106, read_back_resources
called at :118-121 with no clock() check before the call, and the post-hoc
deadline checks at :123-126 and :130-131 that only classify the answer after
the read has already run. The comment at :116-117 acknowledges "a read_back
that ignores [the deadline] can still overrun" but nothing refuses to start a
read_back once the bound has passed. Definitions, imports and callers outside
31-132 are read-only context. (The card's line numbers :100 / :104 / :125-126
were taken against dcd60a84 and sit two lines lower in this checkout.)

Selected branch:
  mxc_cancel.py:118-121  xfail(strict=True)  wait_quiescent consumes the whole
      budget and returns False at the deadline; clock() >= deadline is already
      true at :118, yet read_back_resources(execution, deadline=deadline) is
      called anyway. The minimal fix is `if clock() < deadline:` before :118.
  mxc_cancel.py:118-121  pin  while the deadline has NOT elapsed the read_back
      IS called, once, with the computed deadline (today passes).
  mxc_cancel.py:123-124  pin  a read_back that returns None at the deadline is
      classified timed_out and quarantines (today passes; the pin survives the
      :118 guard because the clock only passes the bound inside the read).

Compared to, without copying their probes: test_gaps11_node_mxc_cancel_a.py
(no prior-verdict, no effect-refusal, no _owned_ids matrix) and
test_gaps27_node_mxc_outcome_cancel_b.py (no pins, no outcome binding).

Reviewer note: test_mxc_cancel.py::test_a_bound_already_elapsed_still_reads_back_
and_quarantines cites "T-454 owner decision Q229" ("the read-back runs whatever
the clock says") and pins the behaviour this xfail calls a defect; the owner
should reconcile the two before the xfail is ever turned into a fix.

No MXC, no Win32, no process, no ledger: every effect is a recording fake and
the clock is scripted. This file writes no files. Signed: Qwen.
"""

from types import SimpleNamespace

import pytest

from archeus.node import mxc_cancel as cancel

EXECUTION = SimpleNamespace(id='exec-3302')
WAIT_S = 5.0
DEADLINE = 5.0                                   # 0.0 start + WAIT_S


class ScriptedClock:
    """Scripted readings popped in order; once the script holds a single value
    every further reading is that value. burn() is how an effect "consumes the
    budget": from then on the clock reads at or past the deadline."""

    def __init__(self, *values):
        self.values = [float(v) for v in values]
        self.reads = 0

    def __call__(self):
        self.reads += 1
        if len(self.values) > 1:
            return self.values.pop(0)
        return self.values[0]

    def burn(self, value):
        self.values = [float(value)]


class Ledger:
    """record(execution, None, None) reads back what is on record; a write
    confirms the verdict it was handed."""

    def __init__(self):
        self.writes = []

    def __call__(self, execution, verdict, facts):
        assert execution is EXECUTION
        if verdict is None:
            return None                          # nothing on record yet
        self.writes.append((verdict, facts))
        return verdict


class ReadBack:
    """Recording read_back_resources fake: notes every call and can burn the
    clock from inside the read to simulate the read itself overrunning."""

    def __init__(self, answer=True, clock=None, burn_at=None):
        self.answer = answer
        self.clock = clock
        self.burn_at = burn_at
        self.calls = []

    def __call__(self, execution, deadline=None):
        assert execution is EXECUTION
        self.calls.append(deadline)
        if self.burn_at is not None:
            self.clock.burn(self.burn_at)
        return self.answer


def _noop_steps(seen):
    def revoke(execution):
        assert execution is EXECUTION
        seen.append('revoke_admission')

    def end(execution):
        assert execution is EXECUTION
        seen.append('end_job')
    return revoke, end


# ── the pinned defect ────────────────────────────────────────────────────────

@pytest.mark.xfail(strict=True, reason='mxc_cancel.py:118: read_back_resources '
                   'runs even after the deadline has passed; the guard at :125 '
                   'only classifies the result after the fact')
def test_read_back_is_not_started_once_wait_consumed_the_whole_budget():
    seen = []
    clock = ScriptedClock(0.0)                   # the only reading before the wait
    read = ReadBack(answer=True)
    wait_deadline = []

    def wait(execution, deadline):
        assert execution is EXECUTION
        seen.append('wait_quiescent')
        wait_deadline.append(deadline)
        clock.burn(DEADLINE + 0.5)                # the wait itself eats the budget
        return False                              # and says: not quiescent

    revoke, end = _noop_steps(seen)
    verdict = cancel.cancel(EXECUTION, revoke, end, wait, read, Ledger(),
                            clock=clock, wait_s=WAIT_S)
    assert verdict in cancel.VERDICTS             # the run completes whatever it finds
    assert wait_deadline == [DEADLINE]            # the wait got the computed bound
    assert seen == ['revoke_admission', 'end_job', 'wait_quiescent']
    assert read.calls == []                       # today it runs anyway: the defect


# ── pins of today's correct behaviour ────────────────────────────────────────

def test_read_back_is_called_while_the_deadline_has_not_elapsed():
    seen = []
    clock = ScriptedClock(0.0, 1.0)              # never reaches the bound
    read = ReadBack(answer=True)

    def wait(execution, deadline):
        assert execution is EXECUTION
        seen.append('wait_quiescent')
        assert deadline == DEADLINE
        return True

    revoke, end = _noop_steps(seen)
    ledger = Ledger()
    verdict = cancel.cancel(EXECUTION, revoke, end, wait, read, ledger,
                            clock=clock, wait_s=WAIT_S)
    assert read.calls == [DEADLINE]               # started once, with the computed bound
    assert seen == ['revoke_admission', 'end_job', 'wait_quiescent']
    assert verdict == cancel.DISPOSED_VERIFIED
    assert ledger.writes[0][0] == cancel.DISPOSED_VERIFIED
    assert ledger.writes[0][1]['read_back'] == 'absent'
    assert ledger.writes[0][1]['faults'] == {}


def test_a_read_back_returning_none_at_the_deadline_is_classified_timed_out():
    seen = []
    clock = ScriptedClock(0.0, 1.0)              # inside the bound when the read starts
    # the read itself completes exactly at the deadline and answers nothing
    read = ReadBack(answer=None, clock=clock, burn_at=DEADLINE)

    def wait(execution, deadline):
        assert execution is EXECUTION
        seen.append('wait_quiescent')
        return True

    revoke, end = _noop_steps(seen)
    ledger = Ledger()
    verdict = cancel.cancel(EXECUTION, revoke, end, wait, read, ledger,
                            clock=clock, wait_s=WAIT_S)
    assert read.calls == [DEADLINE]               # started before the bound, so it runs
    facts = ledger.writes[0][1]
    assert facts['read_back'] == 'timed_out'
    assert facts['faults'] == {'read_back': 'timed_out'}
    assert facts['owned'] is None
    assert verdict == cancel.QUARANTINE_UNVERIFIED
