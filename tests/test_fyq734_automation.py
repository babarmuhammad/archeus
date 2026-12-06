"""fyq734 (T-9417): the rate check and the loop guard decode only the runs that
count (created in the window, for events after the last re-arm), not every run
the automation ever made."""

from archeus.core.application import automations as A
from archeus.core.domain import entities
from archeus.infra.db import rows
from v1.conftest import archeus_home                       # noqa: F401 (fixture)
from v1.integration.test_automation import rig             # noqa: F401 (fixture)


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
