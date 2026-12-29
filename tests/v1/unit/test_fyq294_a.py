"""fyq294: a constrained DECISION moves assessed repositories to STALE on every lifecycle path
(confirm, supersede by confirm, retract, forget), the same as an ARCHITECTURE constraint, and an
unconstrained DECISION moves nothing. Fakes only: no process, no filesystem."""

import dataclasses

import pytest

from archeus.core.application import knowledge as K, lifecycle

from .test_gaps6_core_application_world_a import (REPO_A, SYS, FakeTx, Row,  # noqa: F401
                                                  _id, _item, _project, _repo, _rig)

FORBID = {'kind': 'forbid_dependency', 'spec': {'from': 'a', 'to': 'b'}}


class _TxWithClock(FakeTx):
    now = '2026-11-23T00:00:00'


@pytest.fixture
def _with_events(monkeypatch):
    real = lifecycle.fire

    def fire(*args, **kwargs):
        row, _ = real(*args, **kwargs)
        return row, type('E', (), {'seq': 1})()

    monkeypatch.setattr(lifecycle, 'fire', fire)


def _decision(item_id, *, state='CONFIRMED', constraint=FORBID):
    return _item(item_id, constraint=constraint, state=state, type_='DECISION')


def _stale_fired(tx):
    return ('fire', 'Repository', REPO_A, 'constraints_changed') in tx.log


@pytest.mark.usefixtures('_with_events')
def test_fyq294_confirming_a_constrained_decision_marks_the_assessed_repository_stale():
    item = _id('knowledge_item', 'A')
    tx = FakeTx(_project(), _decision(item, state='CANDIDATE'),
                _repo(REPO_A, path='/src/a', state='CONSISTENT', revision='r1'))
    K.confirm(tx, actor=SYS, knowledge_item_id=item)
    assert _stale_fired(tx)


@pytest.mark.usefixtures('_with_events')
def test_fyq294_superseding_a_constrained_decision_by_confirm_marks_the_repository_stale():
    old, new = _id('knowledge_item', 'A'), _id('knowledge_item', 'B')
    successor = dataclasses.replace(_decision(new).entity, state='CANDIDATE', supersedes_id=old)
    tx = _TxWithClock(_project(), _decision(old), Row(successor),
                _repo(REPO_A, path='/src/a', state='CONSISTENT', revision='r1'))
    K.confirm(tx, actor=SYS, knowledge_item_id=new)
    assert _stale_fired(tx)


@pytest.mark.usefixtures('_with_events')
def test_fyq294_retracting_a_constrained_decision_marks_the_repository_stale():
    item = _id('knowledge_item', 'A')
    tx = FakeTx(_project(), _decision(item),
                _repo(REPO_A, path='/src/a', state='CONSISTENT', revision='r1'))
    K.retract(tx, actor=SYS, knowledge_item_id=item)
    assert _stale_fired(tx)


@pytest.mark.usefixtures('_with_events')
def test_fyq294_forgetting_a_constrained_decision_marks_the_repository_stale():
    item = _id('knowledge_item', 'A')
    tx = FakeTx(_project(), _decision(item),
                _repo(REPO_A, path='/src/a', state='DRIFTED', revision='r1'))
    K.forget(tx, actor=SYS, selector={'ids': [item]}, mode='retract', dry_run=False)
    assert _stale_fired(tx)


@pytest.mark.usefixtures('_with_events')
def test_fyq294_retracting_an_unconstrained_decision_leaves_the_repository_alone():
    item = _id('knowledge_item', 'A')
    tx = FakeTx(_project(), _decision(item, constraint=None),
                _repo(REPO_A, path='/src/a', state='CONSISTENT', revision='r1'))
    K.retract(tx, actor=SYS, knowledge_item_id=item)
    assert not _stale_fired(tx)
