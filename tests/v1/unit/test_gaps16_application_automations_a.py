"""T-1530: the mission lineage of an event in `archeus/core/application/automations.py`
(mission_of at 62-76, scope_of at 79-82, depth_of at 85-95; lines 40-139).

Rows are a dict keyed by (entity class, id) behind a fake `automations.rows.get`, and
`automations.KINDS` is replaced by fake classes, so each probe reads which lookup was made
and what came back. Subjects are real `Ref` values. No database, no clock.
"""

from types import SimpleNamespace

import pytest

from archeus.core.application import automations
from archeus.core.domain import entities
from archeus.core.domain.values import Ref


class FakeTask:
    pass


class FakeVerification:
    pass


@pytest.fixture
def world(monkeypatch):
    store = {}
    lookups = []

    def get(conn, cls, row_id):
        lookups.append((cls, row_id))
        return store.get((cls, row_id))

    monkeypatch.setattr(automations.rows, 'get', get)
    monkeypatch.setattr(automations, 'KINDS', {'task': FakeTask, 'verification': FakeVerification})
    return SimpleNamespace(store=store, lookups=lookups)


def _put(world, cls, row_id, **fields):
    entity = SimpleNamespace(id=row_id, **fields)
    world.store[(cls, row_id)] = SimpleNamespace(entity=entity)
    return entity


def _event(subject, workspace='wsE', project='pE'):
    return SimpleNamespace(subject=subject, workspace=workspace, project=project)


def test_mission_subject_returns_entity_or_none(world):
    mission = _put(world, entities.Mission, 'm1', workspace_id='ws', project_id='p')
    assert automations.mission_of(None, Ref('mission', 'm1')) is mission
    assert automations.mission_of(None, Ref('mission', 'gone')) is None


def test_unknown_kind_and_known_kind_without_row_give_none(world):
    assert automations.mission_of(None, Ref('nonesuch', 'x')) is None
    assert automations.mission_of(None, Ref('task', 'missing')) is None


def test_verification_recurses_to_its_subject_mission(world):
    mission = _put(world, entities.Mission, 'm1', workspace_id='ws', project_id='p')
    _put(world, FakeVerification, 'v1', subject=Ref('mission', 'm1'))
    assert automations.mission_of(None, Ref('verification', 'v1')) is mission


def test_entity_without_mission_id_attribute_gives_none(world):
    _put(world, FakeTask, 't1')
    assert automations.mission_of(None, Ref('task', 't1')) is None
    assert all(cls is not entities.Mission for cls, _ in world.lookups)


def test_mission_id_with_missing_mission_row_gives_none(world):
    _put(world, FakeTask, 't1', mission_id='m-gone')
    assert automations.mission_of(None, Ref('task', 't1')) is None
    assert (entities.Mission, 'm-gone') in world.lookups


def test_empty_mission_id_is_falsy_and_skips_the_lookup(world):
    _put(world, FakeTask, 't1', mission_id='')
    assert automations.mission_of(None, Ref('task', 't1')) is None
    assert all(cls is not entities.Mission for cls, _ in world.lookups)


def test_scope_of_uses_mission_scope_else_event_scope(world):
    _put(world, entities.Mission, 'm1', workspace_id='wsM', project_id='pM')
    _put(world, FakeTask, 't1', mission_id='m1')
    assert automations.scope_of(None, _event(Ref('task', 't1'))) == ('wsM', 'pM')
    assert automations.scope_of(None, _event(Ref('task', 'none'))) == ('wsE', 'pE')


def test_depth_of_automation_run_subject_or_zero_when_row_missing(world):
    _put(world, entities.AutomationRun, 'r1', depth=3)
    assert automations.depth_of(None, _event(Ref('automation_run', 'r1'))) == 3
    assert automations.depth_of(None, _event(Ref('automation_run', 'gone'))) == 0


def test_depth_of_automation_origin_mission_uses_run_depth(world):
    _put(world, entities.Mission, 'm1', workspace_id='ws', project_id='p',
         origin='automation', origin_ref='r1')
    _put(world, entities.AutomationRun, 'r1', depth=2)
    assert automations.depth_of(None, _event(Ref('mission', 'm1'))) == 2


def test_depth_of_automation_origin_with_missing_run_is_zero(world):
    _put(world, entities.Mission, 'm1', workspace_id='ws', project_id='p',
         origin='automation', origin_ref='r-gone')
    assert automations.depth_of(None, _event(Ref('mission', 'm1'))) == 0


def test_depth_of_conversation_origin_mission_is_zero(world):
    _put(world, entities.Mission, 'm1', workspace_id='ws', project_id='p',
         origin='conversation', origin_ref='msg1')
    _put(world, entities.AutomationRun, 'msg1', depth=5)
    assert automations.depth_of(None, _event(Ref('mission', 'm1'))) == 0
