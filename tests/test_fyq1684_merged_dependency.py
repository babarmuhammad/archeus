"""fyq1684: a task starts only when the result it depends on is on the mission branch.

It forks from that branch (p13-design-gate 12.1), so starting between a dependency's
verification and its merge gave the agent a tree without the change it was told to build on.
"""

import json

import pytest

from archeus.core.domain import entities
from v1.conftest import archeus_home  # noqa: F401
from v1.integration.conftest import db  # noqa: F401
from v1.unit.test_gaps24_work_a import AUTO, Rig, task


def _merge_state(rig, tid, state):
    def put(tx, *, actor):
        (body,) = tx.conn.execute('SELECT body FROM tasks WHERE id = ?', (tid,)).fetchone()
        tx.conn.execute('UPDATE tasks SET body = ? WHERE id = ?',
                        (json.dumps(dict(json.loads(body), integration_state=state)), tid))
    rig.do(put)


@pytest.fixture
def waiting(db):  # noqa: F811
    r = Rig(db)
    mid = r.mission()
    r.propose(mid, task('t1', 'read'), task('t2', 'read', depends_on=['t1']))
    r.verifying_task(mid)
    r.do(r.work.record_task_verification, task_id=r.task(mid, 't1').id, verdict='PASSED',
         verifier='code', criteria=[dict(AUTO, index=0, result='satisfied')])
    assert r.task(mid, 't1').state == 'SUCCEEDED'
    return r, mid


@pytest.mark.parametrize('state', ['PENDING', 'MERGING', 'CONFLICT'])
def test_a_task_waits_while_its_dependency_is_not_merged(waiting, state):
    r, mid = waiting
    _merge_state(r, r.task(mid, 't1').id, state)
    assert r.do(r.work.ready_tasks, mission_id=mid)['ready'] == []
    assert r.task(mid, 't2').state == 'PENDING'


@pytest.mark.parametrize('state', [None, 'MERGED', 'ABANDONED'])
def test_a_task_is_released_once_its_dependency_is_settled(waiting, state):
    r, mid = waiting
    _merge_state(r, r.task(mid, 't1').id, state)
    assert r.do(r.work.ready_tasks, mission_id=mid)['ready'] == [r.task(mid, 't2').id]
