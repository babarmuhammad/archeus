"""Owner round 51 (decisions 1 and 6): names and titles are one line, a mission title
is at most 200 characters and its objective 10,000, and an execution cannot end
before it started. All refused with ValueError by the shared entity check."""

import pytest

from archeus.core.domain import entities, ids

WS = ids.new_id('workspace')
PRJ = ids.new_id('project')
MIS = ids.new_id('mission')
TASK = ids.new_id('task')
EXE = ids.new_id('execution')

CONTROLS = ['a\nb', 'a\rb', 'a\tb', 'a\x00b', 'a\x1bb', 'a\x7fb', 'a\x85b', 'a b', 'a b']


@pytest.mark.parametrize('bad', CONTROLS, ids=[repr(c) for c in CONTROLS])
def test_a_workspace_name_refuses_a_control_or_line_break(bad):
    with pytest.raises(ValueError):
        entities.Workspace(id=WS, name=bad)


@pytest.mark.parametrize('bad', CONTROLS, ids=[repr(c) for c in CONTROLS])
def test_a_project_name_and_a_mission_title_refuse_a_control_or_line_break(bad):
    with pytest.raises(ValueError):
        entities.Project(id=PRJ, workspace_id=WS, name=bad)
    with pytest.raises(ValueError):
        entities.Mission(id=MIS, workspace_id=WS, title=bad, objective='o')


def test_a_plain_name_and_a_multi_line_objective_are_taken():
    assert entities.Workspace(id=WS, name='Café Ω').name == 'Café Ω'
    assert entities.Mission(id=MIS, workspace_id=WS, title='t', objective='line\nline').objective


def test_a_mission_title_is_capped_at_200_characters_and_its_objective_at_10000():
    assert entities.Mission(id=MIS, workspace_id=WS, title='t' * 200, objective='o').title
    with pytest.raises(ValueError):
        entities.Mission(id=MIS, workspace_id=WS, title='t' * 201, objective='o')
    entities.Mission(id=MIS, workspace_id=WS, title='t', objective='o' * 10_000)
    with pytest.raises(ValueError):
        entities.Mission(id=MIS, workspace_id=WS, title='t', objective='o' * 10_001)


def _execution(started, ended):
    return entities.Execution(id=EXE, task_id=TASK, mission_id=MIS,
                              started_at=started, ended_at=ended)


def test_an_execution_cannot_end_before_it_started_across_stamp_formats():
    with pytest.raises(ValueError):
        _execution('2026-11-17T10:00:00.000Z', '2026-11-17T09:59:59Z')
    assert _execution('2026-11-17T10:00:00Z', '2026-11-17T10:00:00.500Z').ended_at
    assert _execution('2026-11-17T10:00:00Z', '2026-11-17T10:00:00Z').ended_at
    assert _execution(None, '2026-11-17T09:00:00Z').ended_at
