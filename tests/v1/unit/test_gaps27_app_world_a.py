"""T-1803: projects and repositories in archeus/core/application/world.py (lines 71-99 and
103-139), probes not pinned by test_gaps6_core_application_world_a.py.

Selected branches, with the source line each probe is built to catch:
- 74  discovery refuses a file root, an empty root list and a non-str or relative root before any write
- 78  the ownership lookup matches a repository whose root carries a trailing separator
- 73  create_project with no workspace uses the global workspace for its ownership lookup
- 84  the project keeps every requested root when root_paths is a one-shot iterable (STRICT XFAIL: defect)
- 119 an identical DECISION constraint already CONFIRMED is not "unchanged": a second ARCHITECTURE copy
      is inserted, and drift would then report every violation twice (STRICT XFAIL: defect)

Rig: a fake transaction over synthetic rows that records every write in order; real entities; the
real path_key for the trailing-separator probe; discovery is the real one for the refusals and a
fixed list elsewhere. No git, no subprocess, no network, no Windows-specific call.
"""

import os
from pathlib import Path

import pytest

from archeus.core.application import lifecycle
from archeus.core.application import world as W
from archeus.core.domain import entities, ids
from archeus.core.domain.values import Ref

PRJ = ids.PREFIXES['project'] + '_01ARZ3NDEKTSV4RRFFQ69G5FAA'
OTHER_PRJ = ids.PREFIXES['project'] + '_01ARZ3NDEKTSV4RRFFQ69G5FAB'
WS = ids.PREFIXES['workspace'] + '_01ARZ3NDEKTSV4RRFFQ69G5FAA'
REPO_A = ids.PREFIXES['repository'] + '_01ARZ3NDEKTSV4RRFFQ69G5FAA'
ITEM_A = ids.PREFIXES['knowledge_item'] + '_01ARZ3NDEKTSV4RRFFQ69G5FAA'
SYS = Ref('system', ids.PREFIXES['principal'] + '_01ARZ3NDEKTSV4RRFFQ69G5FAA')


class Row:
    def __init__(self, entity, version=1):
        self.entity = entity
        self.version = version
        self.created_at = None
        self.updated_at = None


class FakeTx:
    def __init__(self, *rows):
        self.store = {}
        self.log = []
        self.conn = self
        for r in rows:
            self.store[(type(r.entity), r.entity.id)] = r

    def get(self, cls, entity_id):
        return self.store.get((cls, entity_id))

    def where(self, cls, **eq):
        return [r for (c, _), r in self.store.items()
                if c is cls and all(getattr(r.entity, k) == v for k, v in eq.items())]

    def insert(self, entity, *, actor):
        self.log.append(('insert', type(entity).__name__))
        row = Row(entity)
        self.store[(type(entity), entity.id)] = row
        return row

    def append(self, event):
        self.log.append(('append', event.type))

    def inserts(self):
        return [e[1] for e in self.log if e[0] == 'insert']


@pytest.fixture(autouse=True)
def _rig(monkeypatch):
    seq = iter(range(10_000))
    letters = 'ABCDEFGHJKMNPQRSTVWXYZ'
    monkeypatch.setattr(W.ids, 'new_id',
                        lambda kind: ids.PREFIXES[kind] + '_01ARZ3NDEKTSV4RRFFQ69G5F'
                        + letters[next(seq) % 22] + 'A')
    monkeypatch.setattr(W.rows, 'get', lambda conn, cls, eid: conn.get(cls, eid))

    def fire(tx, cls, entity_id, trigger, *, actor, reason, **kw):
        return tx.get(cls, entity_id), None
    monkeypatch.setattr(lifecycle, 'fire', fire)


def _repo(path, *, workspace=WS, project=OTHER_PRJ):
    return Row(entities.Repository(id=REPO_A, workspace_id=workspace, project_id=project,
                                   path=path, path_key=W.inspection.path_key(path)))


def _discover_fixed(monkeypatch, found):
    monkeypatch.setattr(W.inspection, 'discover', lambda roots: list(found))


# ── create_project: discovery refusals before any write (world.py:74) ─────

def test_a_root_that_is_a_file_is_refused_before_any_write(tmp_path):
    notes = tmp_path / 'notes.txt'
    notes.write_text('not a repository', encoding='utf-8')
    tx = FakeTx()
    with pytest.raises(ValueError, match='is not a folder'):
        W.create_project(tx, actor=SYS, name='app', root_paths=[str(notes)], workspace_id=WS,
                         walked=W.inspection.search([str(notes)]))
    assert tx.log == []


def test_an_empty_root_list_is_refused_before_any_write():
    tx = FakeTx()
    with pytest.raises(ValueError, match='at least one root path'):
        W.create_project(tx, actor=SYS, name='app', root_paths=[], workspace_id=WS,
                         walked=W.inspection.search([]))
    assert tx.log == []


@pytest.mark.parametrize('make_root', [
    lambda tmp: Path(tmp),
    lambda tmp: os.path.join('relative', 'dir'),
], ids=['pathlib-object', 'relative-string'])
def test_a_root_that_is_not_an_absolute_string_is_refused_before_any_write(tmp_path, make_root):
    tx = FakeTx()
    with pytest.raises(ValueError, match='is not absolute'):
        W.create_project(tx, actor=SYS, name='app', root_paths=[make_root(tmp_path)],
                         workspace_id=WS)
    assert tx.log == []


# ── create_project: ownership lookup by path key (world.py:73, 78) ────────

def test_a_root_with_a_trailing_separator_names_the_repository_already_registered(
        tmp_path, monkeypatch):
    repo = tmp_path / 'app'
    repo.mkdir()
    registered = _repo(str(repo))
    _discover_fixed(monkeypatch, [(str(repo) + os.sep, 'repo')])
    tx = FakeTx(registered)
    with pytest.raises(W.Conflict, match='repository already registered') as exc:
        W.create_project(tx, actor=SYS, name='new', root_paths=[str(repo) + os.sep],
                         workspace_id=WS,
                         walked=W.inspection.search([str(repo) + os.sep]))
    assert exc.value.detail == {'repositories': [
        {'path': str(repo) + os.sep, 'repository_id': REPO_A, 'project_id': OTHER_PRJ}]}
    assert tx.log == []


def test_the_default_workspace_is_the_one_whose_repositories_conflict(tmp_path, monkeypatch):
    repo = tmp_path / 'app'
    repo.mkdir()
    _discover_fixed(monkeypatch, [(str(repo), 'repo')])
    tx = FakeTx(_repo(str(repo), workspace=ids.GLOBAL_WORKSPACE))
    with pytest.raises(W.Conflict):
        W.create_project(tx, actor=SYS, name='new', root_paths=[str(repo)],
                         walked=W.inspection.search([str(repo)]))
    assert tx.log == []


# ── create_project: the roots the project keeps (world.py:84) ─────────────

def test_a_one_shot_iterable_of_roots_is_saved_as_the_requested_roots(tmp_path, monkeypatch):
    monkeypatch.setattr(W.inspection, 'discover', lambda roots: [(r, 'repo') for r in roots])
    tx = FakeTx()
    out = W.create_project(tx, actor=SYS, name='app',
                           root_paths=(root for root in [str(tmp_path)]), workspace_id=WS,
                         walked=W.inspection.search([str(tmp_path)]))
    assert out['project']['root_paths'] == (str(tmp_path),)


# ── declare_constraint: duplicates across item types (world.py:119) ───────

@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: archeus/core/application/world.py:119 accepts only an '
                          'ARCHITECTURE twin as "unchanged", but constraints() at world.py:56 '
                          'counts a CONFIRMED DECISION carrying the same constraint, so a second '
                          'copy is inserted and drift reports every violation twice')
def test_an_identical_confirmed_decision_constraint_is_not_duplicated(monkeypatch):
    spec = {'from': 'app/a', 'to': 'app/b'}
    decision = Row(entities.KnowledgeItem(
        id=ITEM_A, workspace_id=WS, type='DECISION', title='no cross layer import',
        project_id=PRJ, origin='explicit', state='CONFIRMED',
        constraint={'kind': 'forbid_dependency', 'spec': spec}))
    tx = FakeTx(Row(entities.Project(id=PRJ, workspace_id=WS, name='app',
                                     root_paths=('/src',))), decision)
    out = W.declare_constraint(tx, actor=SYS, project_id=PRJ, statement='no cross layer import',
                               kind='forbid_dependency', spec=spec)
    assert out['changed'] is False
    assert tx.inserts() == []
