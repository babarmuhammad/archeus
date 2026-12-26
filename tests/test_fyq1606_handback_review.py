"""fyq1606 (owner Q321; Codex delta55 finding 1): an accept held by an incomplete hand-back keeps
its review and the paid call's end, the mission stays REVIEWING (no second review call), and the
coordinator's waiver lets the verification worker's next pass complete the mission exactly once.
Any other refusal of the accept still rolls the review back.

Built on the skeleton Core (tests/v1/integration/test_skeleton.py). The worker is driven
directly with `calls` set, so `_review_due` is consulted without a real review call."""

from types import SimpleNamespace

import pytest

from archeus.core.application import commands, executions, lifecycle
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.core.verification import worker
from v1.conftest import archeus_home  # noqa: F401 (fixture)
from v1.integration.test_skeleton import core, mission_path  # noqa: F401 (fixture)


def _mark_incomplete(tx, *, actor, execution_id):
    tx.update(entities.Execution, execution_id, {'report_status': 'report_missing'}, actor=actor)
    tx.append(new_event('execution.handback_incomplete', Ref('execution', execution_id), actor,
                        payload={'report_status': 'report_missing', 'missing': []},
                        workspace=ids.GLOBAL_WORKSPACE))


def _reviewing_with_open_hand_back(core):
    mid = core.mission()
    core.until(mid, lambda m: m.state == 'REVIEWING')            # no review recorded yet
    with core.db.read() as conn:
        plan = commands.active_plan(conn, mid).entity
    eid = core.all(entities.Execution, mission_id=mid)[-1].id
    core.do(_mark_incomplete, execution_id=eid)
    return mid, plan.id, eid


def _worker(core):
    return worker.VerifyWorker(core.db, actor=core.system, missions=core.missions,
                               calls=object(), verify=False)


def _due(core, w):
    with core.db.read() as conn:
        return w.plan(conn)


def _record_accept(core, mid, plan_id, ended):
    called = SimpleNamespace(route_decision_id=ids.new_id('route_decision'), attempts=1, account_ref=None, usage=None)
    asked = worker._asked(core.row(entities.Mission, mid).entity)
    return core.do(worker._record_review, missions=core.missions, mission_id=mid, called=called,
                   verdict='accept', summary='', independent=True, reviewer_resource=None,
                   found={}, generation=(plan_id, 0, asked))


def test_a_held_accept_keeps_its_review_and_call_end_and_no_second_review_starts(core, monkeypatch):
    ended = []
    monkeypatch.setattr(worker.C, 'end_call', lambda tx, **kw: ended.append(kw))
    mid, plan_id, eid = _reviewing_with_open_hand_back(core)
    out = _record_accept(core, mid, plan_id, ended)
    assert out['held'] == [{'execution_id': eid, 'report_status': 'report_missing'}]
    assert out['mission'] is None
    assert [r.state for r in core.all(entities.Review, mission_id=mid)] == ['ACCEPTED']
    assert [k['outcome']['state'] for k in ended] == ['ok']
    assert core.row(entities.Mission, mid).entity.state == 'REVIEWING'
    due = _due(core, _worker(core))
    assert ('review', mid) not in due and ('accept', mid) not in due


def test_after_the_waiver_the_mission_completes_exactly_once(core, monkeypatch):
    monkeypatch.setattr(worker.C, 'end_call', lambda tx, **kw: None)
    mid, plan_id, eid = _reviewing_with_open_hand_back(core)
    _record_accept(core, mid, plan_id, [])
    core.do(executions.waive_handback, execution_id=eid, reason='checked the diff by hand')
    w = _worker(core)
    assert ('accept', mid) in _due(core, w)
    assert w.pass_once() == {'changed': True, 'did': 'accept'}
    assert core.row(entities.Mission, mid).entity.state == 'COMPLETED'
    assert mission_path(core.events(), mid).count('COMPLETED') == 1
    assert ('accept', mid) not in _due(core, w)
    assert w.pass_once() == {'changed': False}


def test_another_refusal_of_the_accept_still_rolls_the_review_back(core, monkeypatch):
    monkeypatch.setattr(worker.C, 'end_call', lambda tx, **kw: None)
    mid = core.mission()
    core.until(mid, lambda m: m.state == 'REVIEWING')
    with core.db.read() as conn:
        plan_id = commands.active_plan(conn, mid).entity.id

    def refuse(tx, **kw):
        raise lifecycle.GuardFailed('mission', 'REVIEWING', 'COMPLETED', 'accepted',
                                    SimpleNamespace(guard='accepted', reason='a test refusal'))
    for e in core.all(entities.Execution, mission_id=mid):
        if e.report_status is not None:                  # no hand-back holds the accept here
            core.do(executions.waive_handback, execution_id=e.id, reason='not under test')
    monkeypatch.setattr(core.missions, 'accept', refuse)
    with pytest.raises(lifecycle.GuardFailed, match='a test refusal'):
        _record_accept(core, mid, plan_id, [])
    assert core.all(entities.Review, mission_id=mid) == []
    assert core.row(entities.Mission, mid).entity.state == 'REVIEWING'
