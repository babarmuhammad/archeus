"""An erased knowledge item leaves no copy of its words in the database: `remember ...` puts the
whole text in the title, and events are never rewritten."""

import pytest

from archeus.core.application import knowledge as K
from archeus.core.domain import entities, ids
from test_fyq1529_memory_trim import USER, archeus_home, db  # noqa: F401

SECRET = 'zebra-orchid-4417'


def _stored(database):
    with database.read() as c:
        tables = [n for n, in c.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
        return [t for t in tables for row in c.execute('SELECT * FROM "%s"' % t) if SECRET in repr(tuple(row))]


def _remembered(tx):
    return K.new_item(tx, actor=USER, workspace_id=ids.GLOBAL_WORKSPACE, type='PREFERENCE',
                      title='door code ' + SECRET, origin='explicit', source_kind='user').id


def _promoted(tx):
    first = K.confirm(tx, actor=USER, knowledge_item_id=_remembered(tx))['knowledge_item']['id']
    return first, K.record_feedback(
        tx, actor=USER, subject={'kind': 'knowledge_item', 'id': first}, signal='correction',
        promote={'type': 'PREFERENCE', 'title': 'new code', 'text': SECRET})['promoted']['id']


def _constraint(tx):
    from archeus.core.application import world
    pid = ids.new_id('project')
    tx.insert(entities.Project(id=pid, workspace_id=ids.GLOBAL_WORKSPACE, name='p'), actor=USER)
    return world.declare_constraint(tx, actor=USER, project_id=pid,
                                    statement=SECRET)['knowledge_item']


@pytest.mark.parametrize('make', [_remembered, _promoted, _constraint])
def test_an_erased_item_is_gone_from_every_table(db, make):  # noqa: F811
    made = db.writer.execute(make, {}, idempotency_key='k1')
    made = [made] if isinstance(made, str) else [made['id']] if isinstance(made, dict) else list(made)
    assert _stored(db)
    db.writer.execute(lambda tx: K.forget(tx, actor=USER, selector={'ids': made}, mode='purge', dry_run=False), {})
    assert _stored(db) == []
