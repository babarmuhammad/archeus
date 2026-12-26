"""T-1716 (outcomes): what no test pinned yet. A `by` that is not one of the three
group keys is refused whatever its type; `by_model` counts only the executions that
ended (a running, lost or pending one is no sample); a project that is not there has
no recurring findings and is not an error."""

import pytest

from archeus.core.application import outcomes
from archeus.core.domain import ids
from archeus.infra.db import Database
from v1.unit.test_outcomes_cache import read, run, task


@pytest.fixture
def db(archeus_home):
    d = Database.open()
    yield d
    d.close()


@pytest.mark.parametrize('by', [None, 'Account', 'mission ', True, 0])
def test_a_group_key_that_is_not_one_of_the_three_is_refused_whatever_its_type(db, by):
    with db.read() as conn:
        with pytest.raises(ValueError):
            outcomes.usage(conn, by)


def test_by_model_counts_only_the_executions_that_ended(db):
    mid, tid = task(db)
    run(db, mid, tid, state='ENDED_OK')
    run(db, mid, tid, state='ENDED_ERROR')
    run(db, mid, tid, state='RUNNING')
    run(db, mid, tid, state='LOST')
    (group,) = read(db)
    assert (group['executions'], group['passed'], group['failed'], group['unverified']) == (
        2, 0, 0, 2)


def test_recurring_findings_of_a_project_that_is_not_there_is_empty(db):
    with db.read() as conn:
        assert outcomes.recurring_findings(conn, ids.new_id('project')) == []
