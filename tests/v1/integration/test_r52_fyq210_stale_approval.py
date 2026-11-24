"""Owner question 98 (T-2212 F5): `authorization.request` returns a live approval
(PENDING or APPROVED) of the same hash unchanged, even when it was asked under an older
policy. The probe asks once, then asks again after the policy changed: a step-up is now
needed, or the policy version moved. The old row must end SUPERSEDED (plan_replaced) and
a fresh row must be asked.
"""

import pytest

from archeus.core.application import authorization
from archeus.core.domain import entities
from archeus.infra.db import rows
from v1.integration.test_gaps3_core_application_authorization_a import (  # noqa: F401
    _ask, os_and_ports, world)


def _judged_with(monkeypatch, *, step_up, version):
    real = authorization.evaluate_task

    def now_judged(*a, **k):
        items, judged = real(*a, **k)
        return [dict(i, step_up=step_up) for i in items], dict(judged, policy_version=version)

    monkeypatch.setattr(authorization, 'evaluate_task', now_judged)


@pytest.mark.parametrize('step_up, version', [(True, 'pv-after'), (False, 'pv-after')])
def test_a_live_approval_asked_under_an_older_policy_is_superseded(
        world, db, monkeypatch, step_up, version):  # noqa: F811
    w = world
    first = db.writer.execute(_ask, {'actor': w.actor, 'kind': 'task', 'w': w})
    assert first['new'] is True
    _judged_with(monkeypatch, step_up=step_up, version=version)
    second = db.writer.execute(_ask, {'actor': w.actor, 'kind': 'task', 'w': w})
    with db.read() as r:
        old = rows.get(r, entities.Approval, first['id']).entity.state
    assert second['new'] is True and second['id'] != first['id']
    assert old == 'SUPERSEDED'


def test_a_live_approval_with_a_step_up_the_new_ask_drops_is_superseded(
        world, db, monkeypatch):  # noqa: F811
    w = world
    _judged_with(monkeypatch, step_up=True, version='pv-same')
    first = db.writer.execute(_ask, {'actor': w.actor, 'kind': 'task', 'w': w})
    _judged_with(monkeypatch, step_up=False, version='pv-same')
    second = db.writer.execute(_ask, {'actor': w.actor, 'kind': 'task', 'w': w})
    with db.read() as r:
        old = rows.get(r, entities.Approval, first['id']).entity.state
    assert second['new'] is True and old == 'SUPERSEDED'
