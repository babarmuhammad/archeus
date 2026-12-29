"""T-1477: uncovered branches of `archeus/core/context/assemble.py` (`memory_text` and the
`assemble` return and boundary) that tests/v1/unit/test_memory_consolidation.py and
test_gaps_core_context_assemble.py leave open. The levels and limit_tokens refusals,
the CANDIDATE filter and the redacted, ordered output are already asserted there and
are not repeated.

Fake rows and stubs only: no database, no clock, no subprocess.
"""

from types import SimpleNamespace

import pytest

from archeus.core.context import assemble as A
from archeus.core.domain import entities
from archeus.core.homes import Homes


def _rows(monkeypatch, packages=None, knowledge=None):
    calls = []
    tables = {entities.ContextPackage: packages or {}, entities.KnowledgeItem: knowledge or {}}

    def get(conn, cls, id_):
        calls.append(cls)
        return tables[cls].get(id_)

    monkeypatch.setattr(A.rows, 'get', get)
    return calls


def _package(pid, *items):
    return {pid: SimpleNamespace(entity=SimpleNamespace(items=items))}


def _item(kid, state='CONFIRMED', type_='FACT', title='Title', text='body'):
    return {kid: SimpleNamespace(entity=SimpleNamespace(
        project_id=None, origin='explicit', 
        type=type_, title=title, text=text, state=state, valid_until=None))}


def test_memory_text_skips_a_knowledge_id_it_cannot_find(monkeypatch):
    """assemble.py:485 (`k is not None`): a package item whose knowledge row is gone
    (rows.get returns None) contributes nothing, and the rest of the package still
    renders. Drop the None guard and `k.entity` raises AttributeError on the first
    dangling reference."""
    pkg, gone, kept = 'pkg-1', 'gone-1', 'kept-1'
    _rows(monkeypatch, packages=_package(pkg, {'ref': {'kind': 'knowledge_item', 'id': gone}},
                                         {'ref': {'kind': 'knowledge_item', 'id': kept}}),
          knowledge=_item(kept))
    text = A.memory_text(None, pkg, Homes([], []))
    assert text.split('\n') == [A.MEMORY_HEADER % pkg, '- FACT Title: body']


@pytest.mark.parametrize('state', ['RETRACTED', 'SUPERSEDED', 'EXPIRED'])
def test_memory_text_emits_only_confirmed_items_whatever_else_they_were(monkeypatch, state):
    """assemble.py:485 (`k.entity.state == 'CONFIRMED'`). Retracted, superseded and expired
    items are knowledge the graph no longer stands behind; a package that still names
    them must not put them in a prompt. Widen the test to `!= 'CANDIDATE'` and these
    three leak through."""
    pkg = 'pkg-2'
    _rows(monkeypatch, packages=_package(pkg, {'ref': {'kind': 'knowledge_item', 'id': 'k-2'}}),
          knowledge=_item('k-2', state=state))
    assert A.memory_text(None, pkg, Homes([], [])) == ''


def test_memory_text_looks_up_only_knowledge_item_refs(monkeypatch):
    """assemble.py:482-484 (`if it['ref']['kind'] == 'knowledge_item' else None`): a
    project or mission ref in a package is never read as a KnowledgeItem, even when its
    id happens to match one. Drop the kind test and a KnowledgeItem lookup appears."""
    pkg = 'pkg-3'
    calls = _rows(monkeypatch,
                  packages=_package(pkg, {'ref': {'kind': 'project', 'id': 'k-3'}}),
                  knowledge=_item('k-3'))
    assert A.memory_text(None, pkg, Homes([], [])) == ''
    assert calls == [entities.ContextPackage]


def test_memory_text_scrubs_the_redacted_text_with_the_callers_homes(monkeypatch):
    """assemble.py:489 (`scrub_text(redact(...), homes)`): the secret is redacted before
    scrubbing reaches it, and the homes object is handed on unchanged. A wrapper that
    rebuilds homes, or a swapped redact/scrub order, changes what the second check sees."""
    pkg = 'pkg-4'
    _rows(monkeypatch, packages=_package(pkg, {'ref': {'kind': 'knowledge_item', 'id': 'k-4'}}),
          knowledge=_item('k-4', text='use sk-' + 'q' * 30))
    seen = {}

    def scrub(text, homes):
        seen.update(text=text, homes=homes)
        return text

    monkeypatch.setattr(A, 'scrub_text', scrub)
    homes = Homes([], [])
    A.memory_text(None, pkg, homes)
    assert seen['homes'] is homes
    assert 'sk-' + 'q' * 30 not in seen['text'] and '[redacted]' in seen['text']


def test_assemble_returns_the_selected_body_with_the_gathered_identity(monkeypatch):
    """assemble.py:500-504 (`dict(body, workspace_id=..., project_id=..., subject_kind,
    subject_id, as_of_seq, as_of_at)`): the identity fields come from gather, the subject
    echoes the arguments, and gather and select receive what the caller passed."""
    seen = {}

    def gather(conn, kind, sid, homes):
        seen['gather'] = (kind, sid, homes)
        return {'workspace_id': 'ws', 'project_id': 'pj', 'as_of_seq': 42, 'as_of_at': 'T'}

    def select(g, query, levels, limit_tokens):
        seen['select'] = (query, levels, limit_tokens)
        return {'items': [1]}

    monkeypatch.setattr(A, 'gather', gather)
    monkeypatch.setattr(A, 'select', select)
    out = A.assemble(None, 'mission', 'mid', query='q', levels=('L1',), limit_tokens=1,
                     homes='H')
    assert out == {'items': [1], 'workspace_id': 'ws', 'project_id': 'pj',
                   'subject_kind': 'mission', 'subject_id': 'mid', 'as_of_seq': 42,
                   'as_of_at': 'T'}
    assert seen['gather'] == ('mission', 'mid', 'H')
    assert seen['select'] == ('q', ('L1',), 1)
