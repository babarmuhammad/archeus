"""Defect probes from the r52 worker hunt (branch pv20-fyq72): the verification pass and the
automation schedule pass. Both are driven with fakes; no store, no thread, no process."""

import pytest

from archeus.core.application import automations as A
from archeus.core.application import verification as V
from archeus.core.automation import worker as automation_worker
from archeus.core.verification import worker as verification_worker


class _Db:
    class _Read:
        def __enter__(self):
            return None

        def __exit__(self, *exc):
            return False

    def read(self):
        return self._Read()


@pytest.mark.xfail(strict=True, reason=(
    'VerifyWorker.pass_once returns on the first V.Refused (or lost race), so a due item that '
    'refuses on every pass starves every due item after it; the runtime loop then reruns the '
    'same pass without a wait'))
def test_a_refused_item_does_not_starve_the_due_item_after_it():
    seen = []
    w = verification_worker.VerifyWorker.__new__(verification_worker.VerifyWorker)
    w.db, w.stopping = _Db(), (lambda: False)
    w.plan = lambda conn: [('verify_task', 'A', 'e1'), ('verify_task', 'B', 'e2')]

    def verify_task(task_id, execution_id):
        seen.append(task_id)
        if task_id == 'A':
            raise V.Refused('task A has no lineage a check may take')
        return True
    w._verify_task = verify_task
    w.pass_once()
    assert seen == ['A', 'B']


@pytest.mark.xfail(strict=True, reason=(
    'Automations._fire_due reads the due list outside any try: one unreadable automation '
    'row makes A.due raise, which escapes pass_once and ends the automation thread (Core exit 3), '
    'although the schedules after it are meant to keep firing'))
def test_an_unreadable_due_list_does_not_end_the_schedule_pass(monkeypatch):
    def unreadable(conn, now):
        raise ValueError('an automation row cannot be decoded')
    monkeypatch.setattr(A, 'due', unreadable)
    w = automation_worker.Automations(_Db(), actor=None, clock=lambda: 0.0)
    assert w._fire_due() is False
