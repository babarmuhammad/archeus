"""fyq784 (P20): five reads name their rows in SQL instead of decoding the whole table.
Each test counts decodes through `rows.decode` and checks the read still answers the same."""

import pytest

from archeus.core.application import authorization, commands, outcomes, resources
from archeus.core.application import automations as A
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.infra.db import rows
from v1.conftest import archeus_home                       # noqa: F401 (fixture)
from v1.integration.conftest import db                     # noqa: F401 (fixture)
from v1.integration.test_automation import rig             # noqa: F401 (fixture)
from v1.integration.test_policy import Rig, task

TODAY = '2026-11-14T00:00:00.000Z'
OLD = '2026-11-13T10:00:00.000Z'
TODAY_AT = '2026-11-14T10:00:00.000Z'
NOW_EPOCH = 1794574800.0


@pytest.fixture
def decodes(monkeypatch):
    seen = []
    real = rows.decode

    def counting(cls, record):
        seen.append(cls)
        return real(cls, record)
    monkeypatch.setattr(rows, 'decode', counting)
    return seen


def _seed(tx, *, actor, entity, event, subject, at=None):
    if at is not None:
        tx.now = at
    tx.insert(entity, actor=actor)
    tx.append(new_event(event, subject, actor))


def test_resumable_decodes_only_the_newest_pause_batch(db, decodes):
    r = Rig(db)
    for _ in range(4):
        b = entities.PauseBatch(id=ids.new_id('pause_batch'), mission_ids=(ids.new_id('mission'),))
        r.do(_seed, entity=b, event='pause_batch.created', subject=Ref('pause_batch', b.id))
    newest = r.all(entities.PauseBatch)[-1].id
    del decodes[:]
    with db.read() as conn:
        assert commands.resumable(conn) == (newest, [])
    assert decodes == [entities.PauseBatch]


def test_a_rearmed_automation_does_not_decode_the_runs_before_the_rearm(rig, monkeypatch):
    aid = rig.automation(rate_limit=100)
    for _ in range(20):
        rig.seed()
    rig.pump()
    assert len(rig.runs(aid)) == 20
    rig.do(A.set_state, actor=rig.admin, automation_id=aid, action='disable')
    rig.do(A.set_state, actor=rig.admin, automation_id=aid, action='enable')
    seen, real = [], rows.decode

    def counting(cls, record):
        if cls is entities.AutomationRun:
            seen.append(record['id'])
        return real(cls, record)

    monkeypatch.setattr(rows, 'decode', counting)
    rig.seed()
    rig.pump()
    assert len(seen) < 20, len(seen)


def test_the_expiry_sweep_never_decodes_an_approved_plan(db, monkeypatch):
    r = Rig(db)
    mid = r.mission()
    r.propose(mid, task('t1', 'deploy'))
    r.decide(r.pending(mid))
    assert [(a.kind, a.state) for a in r.all(entities.Approval)] == [('plan', 'APPROVED')]
    seen, real = [], rows.decode

    def counting(cls, record):
        if cls is entities.Approval:
            seen.append(record['id'])
        return real(cls, record)

    monkeypatch.setattr(rows, 'decode', counting)
    assert r.do(authorization.expire_due)['expired'] == []
    assert seen == []


def _account(db, actor):
    return db.writer.execute(resources.register_account, {
        'actor': actor, 'harness_id': 'fake', 'label': 'A', 'auth_kind': 'api_key',
        'auth': {'ok': True, 'detail': 'the probe said so'}})['id']


def _usage(tx, *, actor, account_id, at):
    rd = entities.RouteDecision(id=ids.new_id('route_decision'),
                                subject=Ref('archeus_call', 'brain'), result='selected',
                                decided_by='router', requirements={}, input_snapshot={})
    _seed(tx, actor=actor, entity=rd, event='route.decided',
          subject=Ref('route_decision', rd.id))
    led = entities.UsageLedger(id=ids.new_id('usage_ledger'), route_decision_id=rd.id,
                               account_id=account_id, basis='reported_total', tokens_in=1,
                               tokens_out=1, cost_usd=0.1)
    _seed(tx, actor=actor, entity=led, event='usage.observed',
          subject=Ref('account', account_id), at=at)


def test_ledger_totals_decodes_only_the_rows_since_today(db, decodes):
    r = Rig(db)
    acc = _account(db, r.user)
    for _ in range(5):
        r.do(_usage, account_id=acc, at=OLD)
    r.do(_usage, account_id=acc, at=TODAY_AT)
    del decodes[:]
    with db.read() as conn:
        got = resources.ledger_totals(conn, acc, TODAY, now=NOW_EPOCH, counts={})
    assert got['tokens_today'] == 2
    assert decodes.count(entities.UsageLedger) == 1


def _project(tx, *, actor):
    p = entities.Project(id=ids.new_id('project'), workspace_id=ids.GLOBAL_WORKSPACE, name='p')
    _seed(tx, actor=actor, entity=p, event='project.created', subject=Ref('project', p.id))
    return {'id': p.id}


def test_recurring_findings_decodes_only_the_last_ten_reviews(db, decodes):
    r = Rig(db)
    pid = r.do(_project)['id']
    for n in range(12):
        mid = r.do(commands.create_mission, who=r.user, title='m%d' % n, objective='o',
                   project_id=pid)['id']
        for trig in ('start', 'understood'):
            r.do(r.missions.fire, mission_id=mid, trigger=trig, reason='test')
        r.do(r.missions.context_ready, mission_id=mid)
        r.propose(mid, task('t1', 'deploy'))
        plan = r.all(entities.Plan, mission_id=mid)[0]
        rv = entities.Review(id=ids.new_id('review'), mission_id=mid, plan_id=plan.id,
                             reviewer='model', risks=('same risk',))
        r.do(_seed, entity=rv, event='review.requested', subject=Ref('review', rv.id))
    del decodes[:]
    with db.read() as conn:
        assert [len(g['missions']) for g in outcomes.recurring_findings(conn, pid)] == [10]
    assert decodes.count(entities.Review) == 10
