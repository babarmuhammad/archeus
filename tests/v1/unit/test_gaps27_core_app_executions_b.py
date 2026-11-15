"""Command-level guards of core/application/executions.py (T-gaps27 B, card T-2091).

Probes, by source line:
- executions.py:386-393  record_process: a second start of a running execution is refused
- executions.py:270-273  prepare_process: a finished execution is never prepared again
- executions.py:527-578  record_end: a second report of an end is an invalid transition
- executions.py:1108-1113 limit_until: a reset that is not text holds the default window
- executions.py:386-393  defect: an AWAITING_APPROVAL execution starts without re-checking its
  approval in the same transaction (manager.py:875-882 reads it in an earlier one)

Commands run with lifecycle.load and the event and fire writers swapped out, so only each
command's own guard is under test. No process, harness or Core is started.
"""

from types import SimpleNamespace

import pytest

from archeus.core.application import executions as X
from archeus.core.application import lifecycle

NOW = 1_800_000_000.0


def _exe(**kw):
    base = dict(id='ex-1', mission_id='m-1', task_id='t-1', state='RUNNING', process_seq=1,
                stream_offset=0, usage=None, pressure=None, context=None, served_level=None,
                served_model=None, seed_revision=None, import_revision=None, account_id=None,
                isolated=None, plan_id='p-1', plan_digest='d', policy_decision_id=None,
                hook_seq=0, hook_token_hash=None, route_decision_id=None, summary='',
                adapter_state=None, stop_reason=None, handoff_from=None, attempt=1,
                harness_id='h', charged=None, started_at=None, model='m', exit_reason=None,
                inventory_sha256=None, workdir=None, branch=None, broker_token_hash=None,
                end_state_digest=None, session_id=None, failure=None, ended_at=None,
                create_time=None, pid=None)
    base.update(kw)
    return SimpleNamespace(**base)


class _Tx:
    def __init__(self):
        self.writes = []

    def insert(self, *a, **k):
        self.writes.append(('insert', a))

    def update(self, *a, **k):
        self.writes.append(('update', a))

    def append(self, *a, **k):
        self.writes.append(('append', a))


def _stub(monkeypatch, e):
    seen = []
    monkeypatch.setattr(lifecycle, 'load', lambda tx, cls, id_: SimpleNamespace(entity=e))
    monkeypatch.setattr(X, '_fire', lambda tx, e_id, trigger, *a, **k: seen.append(trigger) or e)
    monkeypatch.setattr(X, '_event', lambda *a, **k: seen.append('event') or SimpleNamespace(seq=1))
    return seen


def test_a_running_execution_is_not_started_a_second_time(monkeypatch):
    seen = _stub(monkeypatch, _exe(state='RUNNING', process_seq=1))
    with pytest.raises(lifecycle.IllegalTrigger):
        X.record_process(_Tx(), actor=None, execution_id='ex-1', pid=42, create_time=1.0,
                         process_seq=1)
    assert seen == []


@pytest.mark.parametrize('state', ['ENDED_OK', 'ENDED_ERROR', 'ENDED_KILLED', 'ABANDONED'])
def test_a_finished_execution_is_never_prepared_or_resumed(monkeypatch, state):
    seen = _stub(monkeypatch, _exe(state=state, process_seq=1))
    tx = _Tx()
    with pytest.raises(lifecycle.IllegalTrigger):
        X.prepare_process(tx, actor=None, execution_id='ex-1', token_digest='t',
                          workdir='w', branch='b', process_seq=2, isolated=False)
    assert tx.writes == [] and seen == []


@pytest.mark.parametrize('state', ['ENDED_OK', 'ENDED_ERROR', 'ENDED_KILLED'])
def test_a_second_report_of_an_end_is_an_invalid_transition(monkeypatch, state):
    seen = _stub(monkeypatch, _exe(state=state, process_seq=1))
    tx = _Tx()
    with pytest.raises(lifecycle.IllegalTrigger):
        X.record_end(tx, actor=None, execution_id='ex-1', exit_code=0)
    assert tx.writes == [] and seen == []


@pytest.mark.parametrize('resets_at', [True, False, float('nan'), float('inf'),
                                       -float('inf'), 1_900_000_000, [], {}])
def test_limit_until_a_reset_that_is_not_text_holds_the_default_window(resets_at):
    assert X.limit_until(resets_at, NOW) == X._iso(NOW + X.LIMIT_DEFAULT_S)


@pytest.mark.xfail(strict=True, reason=(
    "executions.py:386-393 record_process starts an AWAITING_APPROVAL execution on "
    "'resume_approved' without re-reading its approval in this transaction; the APPROVED "
    "check is in manager.py:875-882, an earlier transaction, so a rejection that lands "
    "between them still starts the process. Guard not applied: "
    "test_pins_core_application_executions.py:277 pins AWAITING_APPROVAL -> STARTING with no "
    "approval row, which the guard would refuse"))
def test_an_execution_waiting_on_a_rejected_approval_does_not_start(monkeypatch):
    seen = _stub(monkeypatch, _exe(state='AWAITING_APPROVAL', process_seq=1))
    monkeypatch.setattr(X, '_approval', lambda conn, e: SimpleNamespace(
        id='a-1', state='REJECTED'))
    try:
        X.record_process(_Tx(), actor=None, execution_id='ex-1', pid=42, create_time=1.0,
                         process_seq=1)
    except (lifecycle.IllegalTrigger, ValueError):
        pass
    assert seen == []
