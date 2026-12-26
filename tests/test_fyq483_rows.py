"""Triage-r59 rows of fyq483: G11 (T-2264 F4, a missing meeting notes blob is logged
and held) and G15 (T-9266 F2, automation timestamps read fractions on every interpreter)."""

import logging
from datetime import datetime, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def db(monkeypatch, tmp_path):
    from archeus.infra.db import Database
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setattr('archeus.core.homes._win_short', lambda path: None)
    d = Database.open()
    yield d
    d.close()


def test_a_missing_notes_blob_is_logged_and_the_event_held(db, monkeypatch, caplog):
    from archeus.core.application import knowledge
    from archeus.core.knowledge import passes
    from archeus.core.domain import ids
    from archeus.core.domain.values import Ref
    from archeus.infra.eventlog import consumers
    actor = Ref('user_device', ids.new_id('principal'))
    meeting = db.writer.execute(knowledge.import_meeting, {
        'actor': actor, 'name': 'n', 'held_at': '2026-01-02', 'notes_sha256': '0' * 64,
        'notes_size': 1, 'imported_from': 'x'})['meeting']['id']

    def missing(artifact_id):
        raise FileNotFoundError(2, 'No such file', artifact_id)
    monkeypatch.setattr(passes, 'read_notes_strict', missing)
    p = passes.Passes(db, actor=actor, calls=None)
    with caplog.at_level(logging.WARNING, logger='archeus.core'):
        with pytest.raises(consumers.Hold):
            p.decisions(meeting)
    assert any('notes blob' in r.getMessage() and meeting in r.getMessage()
               for r in caplog.records)


def test_automation_timestamps_read_fractions_on_every_interpreter():
    from archeus.core.application import automations
    assert automations._epoch('2026-01-01T00:00:00.5Z') == \
        datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp() + 0.5
    assert automations._ago('2026-01-01T00:00:00.5Z', 1) == '2025-12-31T23:59:59.500Z'
