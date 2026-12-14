"""fyq1617 (fyq1606 follow-up): `work.record_review`, the stub-reviewer path, holds the accept
while an execution's hand-back is incomplete and unwaived, as `verification.record_review` does.
The review row and the call's end stand; the verification worker's `_accept_due` makes the accept
once the waiver is recorded."""

from archeus.core.application import executions
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.core.verification import worker
from v1.unit.test_gaps_core_application_work import db, r, task  # noqa: F401 (fixtures)


def _mark_incomplete(tx, *, actor, execution_id):
    tx.update(entities.Execution, execution_id, {'report_status': 'report_missing'}, actor=actor)
    tx.append(new_event('execution.handback_incomplete', Ref('execution', execution_id), actor,
                        payload={'report_status': 'report_missing', 'missing': []},
                        workspace=ids.GLOBAL_WORKSPACE))


def _open_handback(r):
    mid = r.mission()
    r.propose(mid, task('t1', 'read'))
    r.reviewing(mid)
    eid = r.all(entities.Execution, mission_id=mid)[-1].id
    r.do(_mark_incomplete, execution_id=eid)
    return mid, eid


def test_a_held_accept_keeps_its_review_and_leaves_the_mission_reviewing(r):
    mid, eid = _open_handback(r)
    out = r.do(r.work.record_review, mission_id=mid, verdict='accept', reviewer='me')
    assert out['held'] == [{'execution_id': eid, 'report_status': 'report_missing'}]
    assert out['mission'] is None
    assert [x.state for x in r.all(entities.Review, mission_id=mid)] == ['ACCEPTED']
    assert r.m(mid).state == 'REVIEWING'


def test_the_waiver_makes_the_held_accept_due_for_the_worker(r):
    mid, eid = _open_handback(r)
    r.do(r.work.record_review, mission_id=mid, verdict='accept', reviewer='me')
    w = worker.VerifyWorker(r.db, actor=r.system, missions=r.missions, calls=object(), verify=False)
    with r.db.read() as conn:
        due = w.plan(conn)
    assert ('review', mid) not in due and ('accept', mid) not in due
    r.do(executions.waive_handback, execution_id=eid, reason='checked the diff by hand')
    with r.db.read() as conn:
        assert ('accept', mid) in w.plan(conn)
    assert w.pass_once() == {'changed': True, 'did': 'accept'}
    assert r.m(mid).state == 'COMPLETED'
    assert w.pass_once() == {'changed': False}


def test_an_accept_without_an_open_hand_back_completes_as_before(r):
    mid = r.mission()
    r.propose(mid, task('t1', 'read'))
    r.reviewing(mid)
    out = r.do(r.work.record_review, mission_id=mid, verdict='accept', reviewer='me')
    assert out['held'] == [] and out['mission']['state'] == 'COMPLETED'
