"""fyq1254 (triage C-07): `depth_of` must not read a missing AutomationRun as depth 0.

The two xfail pins assert the refusal (lifecycle.NotFound, the error the module raises for a
missing row). They are strict: they stay red until the owner decides that a missing run row
refuses instead of counting as a root. The pinned tests in test_gaps16_application_automations_a.py
(missing run => 0) are the current behaviour and are not changed here.
"""

from types import SimpleNamespace

import pytest

from archeus.core.application import automations, lifecycle
from archeus.core.domain import entities
from archeus.core.domain.values import Ref


@pytest.fixture
def world(monkeypatch):
    store = {}

    def get(conn, cls, row_id):
        return store.get((cls, row_id))

    monkeypatch.setattr(automations.rows, 'get', get)
    return store


def _put(store, cls, row_id, **fields):
    store[(cls, row_id)] = SimpleNamespace(entity=SimpleNamespace(id=row_id, **fields))


def _event(subject):
    return SimpleNamespace(subject=subject, workspace='wsE', project='pE')


def test_present_run_subject_keeps_its_depth(world):
    _put(world, entities.AutomationRun, 'r1', depth=3)
    assert automations.depth_of(None, _event(Ref('automation_run', 'r1'))) == 3


def test_present_automation_origin_mission_keeps_run_depth(world):
    _put(world, entities.Mission, 'm1', workspace_id='ws', project_id='p',
         origin='automation', origin_ref='r1')
    _put(world, entities.AutomationRun, 'r1', depth=2)
    assert automations.depth_of(None, _event(Ref('mission', 'm1'))) == 2


def test_conversation_origin_mission_stays_root(world):
    _put(world, entities.Mission, 'm1', workspace_id='ws', project_id='p',
         origin='conversation', origin_ref='msg1')
    assert automations.depth_of(None, _event(Ref('mission', 'm1'))) == 0


@pytest.mark.xfail(strict=True, reason='OWNER: a missing AutomationRun row refuses, not depth 0 (C-07)')
def test_missing_run_subject_refuses(world):
    with pytest.raises(lifecycle.NotFound):
        automations.depth_of(None, _event(Ref('automation_run', 'gone')))


@pytest.mark.xfail(strict=True, reason='OWNER: a missing run behind an automation mission refuses (C-07)')
def test_automation_origin_mission_with_missing_run_refuses(world):
    _put(world, entities.Mission, 'm1', workspace_id='ws', project_id='p',
         origin='automation', origin_ref='r-gone')
    with pytest.raises(lifecycle.NotFound):
        automations.depth_of(None, _event(Ref('mission', 'm1')))
