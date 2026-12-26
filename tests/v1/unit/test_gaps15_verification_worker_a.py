"""T-1503: the task due-ness branches of archeus/core/verification/worker.py `_task_due`
(139-163) that test_gaps_core_verification_worker.py leaves open. The retry/hold table
(365-381), the held-once guarded row (396), the running and awaiting rows (416), the
criteria-left-over human row (427) and the git reads and merge base (test_gaps5 59-186)
are already asserted there and are reused through its rig, not copied.

The rig is the real worker over a real database; the node is a fake that fails the test on
any call it was not given. No git, process, network or run directory is touched.
"""

import pytest

from v1.unit import test_gaps_core_verification_worker as W

AUTO, HUMAN, OK0 = W.AUTO, W.HUMAN, W.OK0


@pytest.fixture
def rig(tmp_path):
    """The one rig per test, as test_gaps_core_verification_worker.py makes it."""
    made = []

    def make(**kw):
        assert not made, 'one rig per test: two share the one database'
        made.append(W._Rig(tmp_path, **kw))
        return made[0]
    yield make
    for r in made:
        r.close()


def test_a_task_not_waiting_for_verification_is_never_due(rig):
    # worker.py:140-141: the first test of _task_due. With no verification row at all, a
    # VERIFYING task would be due a verify_task (146-147); a SUCCEEDED one is not.
    r = rig(task_state='SUCCEEDED', acceptance=(AUTO,))
    assert r.plan() == []
    r.vrow(state='PASSED', criteria=(OK0,))
    assert r.plan() == []


def test_rows_of_another_execution_or_another_subject_do_not_satisfy_the_task(rig):
    # worker.py:145: `mine` keeps only the task's rows of the verified execution. A PASSED
    # row of another attempt, or one on the mission, must not stop the task's own check
    # (the task still needs a verify_task). Without the filters the PASSED row covers
    # criterion 0 and the plan would be [] or a verify_human.
    r = rig(acceptance=(AUTO,))
    other = r.erow(state='ENDED_ERROR', process_seq=3)
    r.vrow(state='PASSED', criteria=(OK0,), execution_id=other)
    r.vrow(subject='mission', state='PASSED', criteria=(OK0,))
    assert r.plan() == [('verify_task', r.tid, r.eid)]


def test_a_passed_row_that_satisfies_every_criterion_is_not_asked_of_a_person(rig):
    # worker.py:161-162, the false arm of `V.uncovered`: all PASSED and nothing left
    # uncovered means no verify_human. The true arm is asserted by the existing
    # criteria-left-over test (test_gaps_core_verification_worker.py:427).
    r = rig(acceptance=(AUTO, HUMAN))
    r.vrow(state='PASSED', criteria=(OK0, dict(OK0, index=1, text='b')))
    assert r.plan() == []


def test_an_engine_row_does_not_satisfy_the_workers_own_check(rig):
    # Owner Q76: the engine's verdict on the same execution is not the worker's check.
    # Engine rows carry no verifier_version (work._verify), worker rows always do, so the
    # PASSED engine row leaves the worker's verify_task due.
    r = rig(acceptance=(AUTO,))
    r.vrow(state='PASSED', criteria=(OK0,), verifier_version=None)
    assert r.plan() == [('verify_task', r.tid, r.eid)]
