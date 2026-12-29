"""Gap probes for archeus/core/application/knowledge.py selector resolution (_selected)
as forget reads it. Fake tx records where() kwargs; _load is monkeypatched; forget runs
dry-run only. No database, no clock. Each test names the source branch it catches."""

from types import SimpleNamespace

import pytest

from archeus.core.application import knowledge as K
from archeus.core.domain import entities, ids
from archeus.core.domain.values import Ref


class FakeTx:

    def __init__(self, rows=()):
        self.rows = list(rows)
        self.where_calls = []
        self.updates = []

    def where(self, cls, **eq):
        self.where_calls.append((cls, eq))
        return [] if cls is entities.Relation else list(self.rows)

    def update(self, *a, **kw):
        self.updates.append((a, kw))


def row(id_='kin_1', state='CONFIRMED', source=None, purged=False):
    e = SimpleNamespace(id=id_, state=state, purged=purged, source_ref=source,
                        source_kind='user', route_decision_id=None, workspace_id='ws_global',
                        project_id='project_x')
    return SimpleNamespace(entity=e)


@pytest.mark.parametrize('selector', [{}, [], 'project_x'])
def test_an_empty_or_non_dict_selector_is_refused(selector):
    """knowledge.py:150-151 the selector must be a non-empty dict."""
    with pytest.raises(ValueError, match='names ids, or a project'):
        K._selected(FakeTx(), selector)


@pytest.mark.parametrize('key', ['project_id', 'type', 'source_id'])
def test_a_non_string_selector_field_is_refused_and_none_is_accepted(key):
    """knowledge.py:152-154 each field is a str or None."""
    with pytest.raises(ValueError, match='are strings'):
        K._selected(FakeTx(), {'project_id': 'p', key: 7})
    assert K._selected(FakeTx(), {'ids': [], key: None}) == []


def test_ids_must_be_a_list_of_strings(monkeypatch):
    """knowledge.py:155-158 a non-list ids, or a non-str element, is refused."""
    monkeypatch.setattr(K, '_load', lambda tx, i: i)
    with pytest.raises(ValueError, match='list of strings'):
        K._selected(FakeTx(), {'ids': 'kin_1'})
    with pytest.raises(ValueError, match='list of strings'):
        K._selected(FakeTx(), {'ids': ['kin_1', 2]})


def test_a_valid_ids_list_loads_each_and_ignores_project_type_and_source(monkeypatch):
    """knowledge.py:159 returns the loaded rows; project_id, type and source_id are not read
    from the where call."""
    monkeypatch.setattr(K, '_load', lambda tx, i: ('loaded', i))
    tx = FakeTx()
    got = K._selected(tx, {'ids': ['kin_1', 'kin_2'], 'project_id': 'p', 'type': 't',
                           'source_id': 's'})
    assert got == [('loaded', 'kin_1'), ('loaded', 'kin_2')]
    assert tx.where_calls == []


def test_a_type_without_a_project_is_refused():
    """knowledge.py:160-162 no project_id, even with a type, raises."""
    with pytest.raises(ValueError, match='needs a project_id'):
        K._selected(FakeTx(), {'type': 'preference'})


def test_eq_keeps_an_empty_project_id_and_drops_none_values():
    """knowledge.py:160 only None is dropped, so project_id '' still filters the where."""
    tx = FakeTx()
    K._selected(tx, {'project_id': '', 'type': None})
    assert tx.where_calls == [(entities.KnowledgeItem, {'project_id': ''})]


def test_the_type_reaches_the_where_call():
    """knowledge.py:163 the type filter is part of the project query."""
    tx = FakeTx()
    K._selected(tx, {'project_id': 'project_x', 'type': 'preference'})
    assert tx.where_calls == [(entities.KnowledgeItem,
                               {'project_id': 'project_x', 'type': 'preference'})]


def test_source_id_keeps_only_rows_whose_source_ref_matches_and_drops_null_sources():
    """knowledge.py:164-166 a row with source_ref None is excluded, a mismatch too."""
    match = row('kin_a', source=Ref('source', 'src_1'))
    other = row('kin_b', source=Ref('source', 'src_2'))
    none = row('kin_c', source=None)
    got = K._selected(FakeTx([match, other, none]),
                      {'project_id': 'project_x', 'source_id': 'src_1'})
    assert [r.entity.id for r in got] == ['kin_a']


@pytest.mark.parametrize('source_id', ['', None])
def test_a_falsy_source_id_applies_no_filter(source_id):
    """knowledge.py:164 a falsy source_id keeps every row the project query returned."""
    rows_ = [row('kin_a'), row('kin_b', source=Ref('source', 'src_2'))]
    got = K._selected(FakeTx(rows_), {'project_id': 'project_x', 'source_id': source_id})
    assert got == rows_


def test_with_ids_present_a_source_id_is_ignored(monkeypatch):
    """knowledge.py:155-159 the ids branch returns before the source filter at 164."""
    monkeypatch.setattr(K, '_load', lambda tx, i: ('loaded', i))
    assert K._selected(FakeTx(), {'ids': ['kin_1'], 'source_id': 'src_9'}) == [
        ('loaded', 'kin_1')]


def test_a_dry_run_forget_lists_confirmed_and_candidate_rows_and_changes_nothing():
    """knowledge.py:178-185 a CONFIRMED row goes to RETRACTED; a CANDIDATE takes the reject
    trigger and also goes to RETRACTED (not kept); a purged row is skipped; the dry run
    writes nothing."""
    tx = FakeTx([row('kin_c', 'CONFIRMED'), row('kin_d', 'CANDIDATE'),
                 row('kin_e', 'RETRACTED', purged=True)])
    out = K.forget(tx, actor=Ref('user_device', ids.new_id('principal')),
                   selector={'project_id': 'project_x'}, mode='purge', dry_run=True)
    assert [(c['id'], c['from'], c['to'], c['purge']) for c in out['changes']] == [
        ('kin_c', 'CONFIRMED', 'RETRACTED', True),
        ('kin_d', 'CANDIDATE', 'RETRACTED', True)]
    assert out['changed'] is False and tx.updates == []
