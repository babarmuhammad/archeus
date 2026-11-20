"""Owner question 98 (T-2212 F5): `authorization.request` returns a live approval
(PENDING or APPROVED) of the same hash unchanged, even when it was asked under an older
policy. The probe asks once, then asks again after the policy changed: a step-up is now
needed, or the policy version moved. The old row must end SUPERSEDED (plan_replaced) and
a fresh row must be asked. Strict xfail: fails under --runxfail for the reason in its marker.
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
@pytest.mark.xfail(strict=True, reason='authorization.request returns a live approval asked '
                   'under an older policy unchanged (request ~367-374): the old row stays '
                   'PENDING and no fresh row is asked, although step_up or policy_version '
                   'differs from the current ask')
def test_a_live_approval_asked_under_an_older_policy_is_superseded(
        world, db, monkeypatch, step_up, version):
    w = world
    first = db.writer.execute(_ask, {'actor': w.actor, 'kind': 'task', 'w': w})
    assert first['new'] is True
    _judged_with(monkeypatch, step_up=step_up, version=version)
    second = db.writer.execute(_ask, {'actor': w.actor, 'kind': 'task', 'w': w})
    with db.read() as r:
        old = rows.get(r, entities.Approval, first['id']).entity.state
    assert second['new'] is True and second['id'] != first['id']
    assert old == 'SUPERSEDED'
