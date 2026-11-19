"""Hunt z probes (round 52, archeus/core/application): strict xfails for two defects.

A promotion may name an item of another project as the one it supersedes, and
an expiry at the calendar's edge escapes the rule parser as an OverflowError.
Real database over the test's own home (archeus_home); no OS call, no network."""

import pytest

from archeus.core.application import authorization as A
from archeus.core.application import knowledge as K
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.infra.db import Database

USER = Ref('user_device', ids.new_id('principal'))


@pytest.fixture
def db(archeus_home):
    d = Database.open()
    try:
        yield d
    finally:
        d.close()


def _seed(db, *ents):
    def work(tx, ents):
        for e in ents:
            tx.insert(e, actor=USER)
        tx.append(new_event('project.created', Ref('project', ids.new_id('project')), USER,
                            payload={}, workspace=ids.GLOBAL_WORKSPACE))
    db.writer.execute(work, {'ents': list(ents)})


def _run(db, command, **kw):
    return db.writer.execute(command, dict(kw, actor=USER))


def _project(db, name):
    p = entities.Project(id=ids.new_id('project'), workspace_id=ids.GLOBAL_WORKSPACE, name=name)
    _seed(db, p)
    return p.id


def _mission(db, project_id):
    m = entities.Mission(id=ids.new_id('mission'), workspace_id=ids.GLOBAL_WORKSPACE,
                         title='Ship it', objective='Ship it once', state='COMPLETED',
                         project_id=project_id)
    _seed(db, m)
    return m.id


def _item(db, *, project_id, state, title):
    k = entities.KnowledgeItem(id=ids.new_id('knowledge_item'),
                               workspace_id=ids.GLOBAL_WORKSPACE, type='LESSON', title=title,
                               text='', origin='explicit', state=state, project_id=project_id,
                               source_kind='user')
    _seed(db, k)
    return k.id


@pytest.mark.xfail(strict=True, reason='record_feedback accepts a promotion whose supersedes_id '
                   'names a live item of another project')
def test_a_promotion_cannot_supersede_an_item_of_another_project(db):
    mine, other = _project(db, 'mine'), _project(db, 'other')
    mid = _mission(db, mine)
    old = _item(db, project_id=other, state='CONFIRMED', title='Fact of the other project')
    with pytest.raises(ValueError, match='another project'):
        _run(db, K.record_feedback, subject={'kind': 'mission', 'id': mid}, signal='negative',
             promote={'type': 'LESSON', 'title': 'New', 'supersedes_id': old})


@pytest.mark.xfail(strict=True, reason='_expiry lets OverflowError out for a timestamp whose UTC '
                   'form falls outside the datetime range')
def test_an_expiry_at_the_edge_of_the_calendar_is_a_value_error():
    with pytest.raises(ValueError):
        A._expiry('0001-01-01T00:00:00+01:00')
