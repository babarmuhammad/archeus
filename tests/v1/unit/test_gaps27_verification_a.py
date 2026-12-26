"""T-1767: branches of archeus/core/application/verification.py that no other unit
test pins. Each probe names the source lines it leans on:

- start refuses a subject that is neither a task nor a mission: lines 207-208.
- record_review refuses a user review from a non-device actor: lines 574-575.
- record_merge refuses an outcome that is neither merged nor conflict: lines 505-513.
- abandon_integration without a reason records the default reason: line 540.
- mergeable_revision gives None when the passing row's execution is missing: lines 138-141.
- _still_held is False when no plan is in force: lines 446-448.
- hold names WITHHELD for a guarded mission: lines 366-370.
- readings gives unknown to a criterion without its own result, and to an automatic one
  under ERROR: lines 72-75.
- settle_task keeps a task VERIFYING when no execution ended OK: lines 296-310.

Nothing here touches a database, git or a process: lifecycle.load, _fire, active_plan,
verified_execution and the store lookups are replaced, and each test passes a stub transaction.
"""

from types import SimpleNamespace as NS

import pytest

from archeus.core.application import verification as V
from archeus.core.domain import entities
from archeus.core.domain.values import Ref


def _loader(rows):
    return lambda tx, cls, eid: NS(entity=rows[(cls, eid)])


def test_start_refuses_a_subject_that_is_neither_a_task_nor_a_mission():
    with pytest.raises(V.Refused, match='a verification is of a task or a mission'):
        V.start(None, actor='a', missions=(), subject=Ref('execution', 'e1'), verifier='code')


def test_a_user_review_from_a_principal_that_is_not_a_device_is_refused(monkeypatch):
    monkeypatch.setattr(V.lifecycle, 'load',
                        _loader({(entities.Mission, 'm1'): NS(id='m1', state='REVIEWING')}))
    with pytest.raises(V.Refused, match='a user review is recorded by a user device'):
        V.record_review(None, actor=Ref('brain', 'b1'), missions=(), mission_id='m1',
                        verdict='accept', reviewer='user', user=True)


def test_a_merge_outcome_that_is_neither_merged_nor_conflict_is_a_value_error(monkeypatch):
    rows = {(entities.Task, 't1'): NS(id='t1', mission_id='m1', integration_state='MERGING'),
            (entities.Mission, 'm1'): NS(id='m1')}
    monkeypatch.setattr(V.lifecycle, 'load', _loader(rows))
    monkeypatch.setattr(V, 'mergeable_revision', lambda conn, t: 'r1')
    with pytest.raises(ValueError, match='a merge is merged or conflict'):
        V.record_merge(NS(conn=None), actor=Ref('brain', 'b1'), missions=(), task_id='t1',
                       outcome='squashed')


@pytest.mark.parametrize('reason, expected', [
    ('', 'abandoned by the user'),
    (None, 'abandoned by the user'),
    ('lost the race', 'lost the race'),
])
def test_abandon_records_the_reason_or_the_default(monkeypatch, reason, expected):
    fired = []
    monkeypatch.setattr(V.lifecycle, 'load',
                        _loader({(entities.Task, 't1'): NS(id='t1')}))
    monkeypatch.setattr(V, '_fire', lambda tx, cls, eid, trigger, actor, why, **kw:
                        fired.append((trigger, why)))
    out = V.abandon_integration(None, actor=Ref('user_device', 'd1'), task_id='t1',
                                reason=reason)
    assert fired == [('user_abandons', expected)]
    assert out == {'task_id': 't1', 'integration_state': 'ABANDONED'}


@pytest.mark.parametrize('execution_row, expected', [
    (None, None),
    (NS(isolated=False), 'r1'),
])
def test_a_passed_row_whose_execution_is_missing_gives_no_revision(
        monkeypatch, execution_row, expected):
    row = NS(state='PASSED', subject=Ref('task', 't1'), plan_id='p1', execution_id='x1',
             revision='r1')
    monkeypatch.setattr(V, '_where', lambda conn, cls, **eq: [NS(entity=row)])
    monkeypatch.setattr(V, 'verified_execution', lambda conn, t: None)
    monkeypatch.setattr(V, '_get', lambda conn, cls, eid: execution_row)
    assert V.mergeable_revision(None, NS(id='t1', plan_id='p1')) == expected


def test_still_held_is_false_when_no_plan_is_in_force(monkeypatch):
    monkeypatch.setattr(V, 'active_plan', lambda conn, mid: None)
    assert V._still_held(NS(conn=None), NS(id='m1')) is False


def test_a_hold_of_a_guarded_mission_names_the_withheld_reason(monkeypatch):
    rows = {(entities.Verification, 'v1'): NS(id='v1', state='ERROR',
                                              subject=Ref('mission', 'm1'), error='boom'),
            (entities.Mission, 'm1'): NS(id='m1', state='BLOCKED')}
    monkeypatch.setattr(V.lifecycle, 'load', _loader(rows))
    monkeypatch.setattr(V, 'unconfined', lambda conn, mid: False)
    held = []

    def _hold(tx, actor, missions, m, row, why):
        held.append(why)
        return {'verification_id': row.entity.id, 'held': True}

    monkeypatch.setattr(V, '_hold', _hold)
    out = V.hold(NS(conn=None), actor='a', missions=(), verification_id='v1')
    assert held == [V.WITHHELD]
    assert out == {'verification_id': 'v1', 'held': True}


@pytest.mark.parametrize('check, state', [
    ('manual', 'PASSED'),
    ('manual', 'FAILED'),
    ('automatic', 'ERROR'),
])
def test_a_criterion_without_a_result_of_its_own_reads_unknown(check, state):
    out = V.readings([{'check': check, 'index': 0}], state)
    assert out[0]['result'] == 'unknown'


def test_settle_task_keeps_a_task_verifying_when_no_execution_ended_ok(monkeypatch):
    task = NS(id='t1', key='k1', state='VERIFYING', plan_id='p1', acceptance=(),
              mission_id='m1')
    monkeypatch.setattr(V.lifecycle, 'load', _loader({(entities.Task, 't1'): task}))
    monkeypatch.setattr(V, 'verified_execution', lambda conn, t: None)
    fired = []
    monkeypatch.setattr(V, '_fire', lambda *a, **k: fired.append(a))
    tx = NS(conn=None, where=lambda cls, **eq: [])
    assert V.settle_task(tx, actor='a', task_id='t1') == {'state': 'VERIFYING',
                                                          'changed': False}
    assert fired == []
