"""R52 probes for archeus/core/application/authorization.py: the expiry normalisation of
a rule's timestamp, what an approval covers (exact item, step-up given), which approvals
are usable at a clock (action ones expire, approved plan and task ones do not, D8), and
the expiry sweep (pending ones end, approved action ones end, approved plan ones stay).
Pure calls and fakes for the row readers and the lifecycle; no database.
"""

from types import SimpleNamespace

import hashlib

import pytest

from archeus.core.application import authorization as A
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from v1.conftest import archeus_home                       # noqa: F401 (fixture)
from v1.integration.conftest import db                     # noqa: F401 (fixture)
from v1.integration.test_policy import Rig

NOW = '2026-06-01T00:00:00.000Z'


def _approval(**over):
    base = dict(id='apr_1', kind='action', state='APPROVED', expires_at='2026-12-01T00:00:00.000Z',
                step_up=False, items=({'task': 'tsk_1', 'action': {'action_class': 'exec'}},),
                action_hash='h_1', policy_version='pv')
    base.update(over)
    return SimpleNamespace(**base)


def test_an_expiry_without_a_timezone_is_refused_and_an_offset_is_taken_as_utc():
    with pytest.raises(ValueError):
        A._expiry('2026-06-01T00:00:00')
    assert A._expiry('2026-06-01T02:00:00+02:00') == '2026-06-01T00:00:00.000Z'
    assert A._expiry(None) is None


def test_an_approval_covers_exactly_its_item_and_a_step_up_must_have_been_given():
    a = _approval()
    item = {'task': 'tsk_1', 'action': {'action_class': 'exec'}}
    assert A._covers(a, item, False) is True
    assert A._covers(a, {'task': 'tsk_1', 'action': {'action_class': 'write'}}, False) is False
    assert A._covers(a, {'task': 'tsk_2', 'action': {'action_class': 'exec'}}, False) is False
    assert A._covers(a, item, True) is False
    assert A._covers(_approval(step_up=True), item, True) is True


def test_an_action_approval_past_its_expiry_is_not_usable_and_a_live_one_is(monkeypatch):
    expired = _approval(expires_at=NOW)
    monkeypatch.setattr(A, 'live_approval', lambda conn, h: SimpleNamespace(entity=expired))
    assert A._usable(None, 'h_1', NOW, 'pv', False) is None
    live = _approval()
    monkeypatch.setattr(A, 'live_approval', lambda conn, h: SimpleNamespace(entity=live))
    assert A._usable(None, 'h_1', NOW, 'pv', False) is live


def test_an_approved_plan_approval_stays_usable_past_its_expiry_by_design(monkeypatch):
    plan = _approval(kind='plan', expires_at='2026-01-01T00:00:00.000Z')
    monkeypatch.setattr(A, 'live_approval', lambda conn, h: SimpleNamespace(entity=plan))
    assert A._usable(None, 'h_plan', NOW, 'pv', False) is plan


def test_the_expiry_sweep_ends_pending_and_approved_action_approvals_and_keeps_approved_plans(
        db, monkeypatch):
    r = Rig(db)
    mid = r.mission()
    specs = [('p_pending', 'plan', 'PENDING', NOW), ('a_approved', 'action', 'APPROVED', NOW),
             ('pl_approved', 'plan', 'APPROVED', NOW),
             ('a_live', 'action', 'APPROVED', '2099-01-01T00:00:00.000Z')]
    names = {}

    def put(tx, actor):
        for name, kind, state, expires_at in specs:
            a = entities.Approval(id=ids.new_id('approval'), subject=Ref('mission', mid),
                                  kind=kind, action_hash=hashlib.sha256(name.encode()).hexdigest(),
                                  requested_by=r.user.id, mission_id=mid, state=state,
                                  expires_at=expires_at)
            names[a.id] = name
            tx.insert(a, actor=actor)
            tx.append(new_event('approval.requested', Ref('approval', a.id), actor))
    r.do(put)
    fired = []
    monkeypatch.setattr(A.lifecycle, 'fire',
                        lambda tx, cls, eid, trigger, **kw: fired.append((names[eid], trigger)))
    out = db.writer.execute(A.expire_due, {'actor': r.user})
    assert fired == [('p_pending', 'ttl_elapsed'), ('a_approved', 'ttl_elapsed')]
    assert {'expired': [names[i] for i in out['expired']]} == {'expired': ['p_pending', 'a_approved']}


def test_the_action_ttl_is_two_hours_and_the_plan_and_task_ttl_are_a_day():
    assert A.TTL['action'].total_seconds() == 2 * 3600
    assert A.TTL['plan'].total_seconds() == A.TTL['task'].total_seconds() == 24 * 3600
