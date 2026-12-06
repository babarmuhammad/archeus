"""fyq734 (T-9417): the expiry sweep reads only the approvals that can expire
(PENDING, and APPROVED action approvals), never an APPROVED plan approval."""

from archeus.core.application import authorization
from archeus.core.domain import entities
from archeus.infra.db import rows
from v1.conftest import archeus_home                       # noqa: F401 (fixture)
from v1.integration.conftest import db                     # noqa: F401 (fixture)
from v1.integration.test_policy import Rig, task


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
