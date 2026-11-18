import pytest

from archeus.core.application import knowledge as K
from archeus.core.domain import entities, ids
from archeus.core.domain.values import Ref
from archeus.infra.db import Database, rows


@pytest.fixture
def db(archeus_home):
    d = Database.open()
    yield d
    d.close()


@pytest.mark.xfail(strict=True, reason='knowledge._selected keeps duplicate ids: the second '
                   'pass retracts a RETRACTED item (illegal transition), the transaction rolls back')
def test_a_selector_naming_one_id_twice_retracts_it_once(db):
    actor = Ref('system', ids.new_id('principal'))
    pid = ids.new_id('project')
    made = {}

    def seed(tx, **_):
        tx.insert(entities.Project(id=pid, workspace_id=ids.GLOBAL_WORKSPACE, name=pid,
                                   root_paths=[]), actor=actor)
        made['id'] = K.new_item(tx, actor=actor, workspace_id=ids.GLOBAL_WORKSPACE,
                                project_id=pid, type='LESSON', title='dup', origin='explicit',
                                source_kind='user').id
    db.writer.execute(seed, {})
    selector = {'ids': [made['id'], made['id']]}
    dry = db.writer.execute(K.forget, {'actor': actor, 'selector': selector, 'dry_run': True})
    assert [c['id'] for c in dry['changes']] == [made['id']]
    out = db.writer.execute(K.forget, {'actor': actor, 'selector': selector, 'dry_run': False})
    assert out['changed'] and [c['id'] for c in out['changes']] == [made['id']]
    with db.read() as r:
        assert [x.entity.state for x in rows.where(r, entities.KnowledgeItem)] == ['RETRACTED']
