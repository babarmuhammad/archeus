"""R52 probes for T-2213 finding F9 (Mission.priority is not type-checked).

Mission.priority is dispatch order across missions. Mission._check checks
max_replans and decided_plan_version for int and not bool, but priority is
checked by nothing, so a string, a bool or a float is stored. The sign and the
bound are an owner decision and are not probed here: negative priorities are in
use (tests/v1/e2e/test_spa_priority.py sends -2).
Pure entity construction: no files, no processes, no network.
"""

import pytest

from archeus.core.domain import entities, ids


def _mission(**over):
    fields = dict(id=ids.new_id('mission'), workspace_id=ids.GLOBAL_WORKSPACE,
                  title='t', objective='o')
    fields.update(over)
    return entities.Mission(**fields)


def test_an_int_priority_is_kept():
    assert _mission(priority=3).priority == 3


@pytest.mark.xfail(strict=True, reason='domain/entities.py Mission._check reads max_replans and '
                   'decided_plan_version but not priority, so a string, a bool or a float is '
                   'stored as the dispatch order')
@pytest.mark.parametrize('priority', ['5', True, 1.5])
def test_a_mission_priority_that_is_not_an_int_is_refused(priority):
    with pytest.raises(ValueError):
        _mission(priority=priority)
