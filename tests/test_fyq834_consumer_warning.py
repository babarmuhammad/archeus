import logging

import pytest

from archeus.infra.eventlog import consumers


@pytest.fixture
def db(monkeypatch, tmp_path):
    from archeus.infra.db import Database
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setattr('archeus.core.homes._win_short', lambda path: None)
    d = Database.open()
    yield d
    d.close()


def test_a_brand_new_consumer_is_not_said_to_have_been_pruned_past(db, monkeypatch, caplog):
    monkeypatch.setattr(consumers.outbox, 'floor', lambda conn: 5)
    monkeypatch.setattr(consumers.outbox, 'rows_after', lambda conn, start, limit: [])
    with caplog.at_level(logging.WARNING):
        consumers.deliver(db, 'fyq834-new', lambda event: 'done')
    assert not [r for r in caplog.records if 'pruned past' in r.getMessage()]
