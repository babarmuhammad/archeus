"""fyq444 (triage r56 T-9098..9200, groups G20 and G27): defects still open in the
current code. Fake rows and transactions only, no database except the in-memory
SQLite of the quarantine reader."""

import sqlite3
from types import SimpleNamespace

import pytest

from archeus.core.application import automations, calls, conversation
from archeus.core.context import assemble as A
from archeus.core.domain import entities, ids
from archeus.core.homes import Homes


def test_memory_text_scrubs_a_generic_home_shape(monkeypatch):
    item = SimpleNamespace(entity=SimpleNamespace(
        project_id=None, origin='explicit',
        state='CONFIRMED', valid_until=None, type='DECISION', title='Setup', text='copied from /home/alice/notes'))
    pkg = SimpleNamespace(entity=SimpleNamespace(
        items=[{'ref': {'kind': 'knowledge_item', 'id': 'k1'}}]))
    tables = {'k1': item}
    monkeypatch.setattr(A.rows, 'get', lambda conn, cls, id_: (
        pkg if cls is entities.ContextPackage else tables.get(id_)))
    text = A.memory_text(None, 'pkg1', Homes([], []))
    assert 'alice' not in text
    assert 'Setup' in text


class _Tx:
    def __init__(self):
        self.fields = None
        self.row = SimpleNamespace(entity=SimpleNamespace(
            outcome=None, subject=SimpleNamespace(kind='other'), account_id=None,
            account_ref=None, purpose='x', workspace_id=None, project_id=None))

    def get(self, cls, entity_id):
        return self.row

    def update(self, cls, entity_id, fields, actor):
        self.fields = fields

    def insert(self, entity, actor):
        pass

    def append(self, event):
        pass


def test_end_call_reason_scrubs_a_generic_home_shape(monkeypatch):
    monkeypatch.setattr(calls, 'new_event', lambda *a, **k: None)
    tx = _Tx()
    calls.end_call(tx, actor=None, route_decision_id=ids.new_id('route_decision'),
                   outcome={'state': 'failed', 'reason': 'exec: /home/alice/work missing'},
                   spawned=True)
    assert 'alice' not in tx.fields['outcome']['reason']


@pytest.mark.parametrize('value', ['x' * 201])
def test_device_host_label_is_capped(value):
    with pytest.raises(ValueError, match='host_label'):
        entities.Device(id=ids.new_id('device'), principal_id=ids.new_id('principal'),
                        name='phone', platform='android', host_label=value)


def test_device_host_label_within_the_cap_is_kept():
    d = entities.Device(id=ids.new_id('device'), principal_id=ids.new_id('principal'),
                        name='phone', platform='android', host_label="Babar's phone")
    assert d.host_label == "Babar's phone"


class _Missing:
    def get(self, cls, entity_id):
        return None


def test_stale_target_names_a_missing_mission_instead_of_crashing():
    problems = conversation._stale_target(
        _Missing(), {'kind': 'update', 'target': {'kind': 'mission', 'id': 'mission_gone'}})
    assert problems and 'mission_gone' in problems[0]


def test_stale_target_names_a_missing_idea_instead_of_crashing():
    problems = conversation._stale_target(
        _Missing(), {'kind': 'new_work', 'target': {'kind': 'idea', 'id': 'idea_gone'}})
    assert problems and 'idea_gone' in problems[0]


def test_quarantined_reason_keeps_its_first_characters_without_a_space():
    conn = sqlite3.connect(':memory:')
    conn.execute('CREATE TABLE consumer_effects (event_seq INTEGER, consumer TEXT, '
                 'result TEXT, at TEXT)')
    conn.executemany('INSERT INTO consumer_effects VALUES (?, ?, ?, ?)', [
        (1, 'automation', 'quarantined: boom', 't1'),
        (2, 'automation', 'quarantined:bang', 't2')])
    assert [q['error'] for q in automations.quarantined(conn)] == ['boom', 'bang']
