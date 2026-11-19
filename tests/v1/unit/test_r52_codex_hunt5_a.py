"""R52 Codex hunt 5 probe (app1) for archeus/core/application/executions.py: an
execution that is paused after reporting usage, then stopped, must consume its
reported usage once. `record_end` writes the halt's row; `stop` on a PAUSED
execution goes through `refuse`, whose `_ledger(tx, actor, e, None)` falls back
to `e.usage` and writes the same figures again.

Strict xfail: nothing here fixes source."""

import pytest

from archeus.core.application import executions as X
from archeus.core.domain import entities
from archeus.infra.db import Database, rows
from v1.integration.test_routing import Rig


@pytest.fixture
def db(archeus_home):
    d = Database.open()
    yield d
    d.close()


@pytest.fixture
def r(db):
    return Rig(db)


@pytest.mark.xfail(strict=True, reason='executions.py:365 refuse() re-ledgers a paused '
                   'execution whose usage record_end already wrote (double count)')
def test_a_paused_execution_that_reported_usage_and_is_stopped_consumes_it_once(r):
    r.account('A')
    mid = r.ready()
    eid = r.dispatch(mid)['execution_id']
    r.do(r.work.record_spawn, execution_id=eid, pid=1, create_time=1.0)
    r.do(X.record_progress, execution_id=eid, offset=0, events=1)
    r.do(X.pause_work, who=r.system, mission_id=mid)
    r.do(X.record_end, who=r.system, execution_id=eid, exit_code=0, halted=True,
         usage={'input_tokens': 5, 'output_tokens': 2}, usage_total=True)
    with r.db.read() as rd:
        assert rows.get(rd, entities.Execution, eid).entity.state == 'PAUSED'
    r.do(X.stop, who=r.user, execution_id=eid, reason='stopped by the user')
    ledger = r.all(entities.UsageLedger, execution_id=eid)
    assert sum((x.tokens_in or 0) + (x.tokens_out or 0) for x in ledger) == 7
