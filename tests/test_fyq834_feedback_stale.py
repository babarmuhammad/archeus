import pytest

from archeus.core.application import conversation
from archeus.core.domain import ids


@pytest.fixture
def db(monkeypatch, tmp_path):
    from archeus.infra.db import Database
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setattr('archeus.core.homes._win_short', lambda path: None)
    d = Database.open()
    yield d
    d.close()


def test_feedback_about_a_knowledge_item_gone_since_the_reading_asks_instead_of_raising(db):
    proposal = {'kind': 'feedback', 'target': {'kind': 'knowledge_item',
                                               'id': ids.new_id('knowledge_item')},
                'feedback': {'signal': 'good'}}
    stale = db.writer.execute(lambda tx: conversation._stale_target(tx, proposal), {})
    assert stale
