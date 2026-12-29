"""fyq1683: repositories that differ only in case, and the ledger of a call that never spawned."""

import os
from types import SimpleNamespace

import pytest

from archeus.core import calls as OC
from archeus.core.application import world as W
from archeus.core.domain import entities, ids
from archeus.core.world import inspection
from archeus.harnesses.fake import FakeCaller
from v1.conftest import archeus_home  # noqa: F401
from v1.integration.conftest import db  # noqa: F401
from v1.unit.test_gaps27_core_app_calls_outcomes_b import _actors, _ask, _ledgers, _own


class _Tx:
    def __init__(self, *stored):
        self.stored, self.reads = list(stored), 0

    def where(self, cls, **eq):
        self.reads += 1
        return self.stored


def _paths(tmp_path, monkeypatch, *names):
    monkeypatch.setattr(W.inspection, 'discover',
                        lambda roots: [(str(tmp_path / n), 'repo') for n in names])


def test_two_repositories_that_differ_only_in_case_are_a_named_conflict(tmp_path, monkeypatch):
    _paths(tmp_path, monkeypatch, 'Foo', 'foo', 'bar')
    with pytest.raises(W.Conflict) as e:
        W.create_project(_Tx(), actor=None, name='p', root_paths=[str(tmp_path)],
                         walked=W.inspection.search([str(tmp_path)]))
    assert [os.path.basename(p) for p in e.value.detail['paths']] == ['Foo', 'foo']


def test_the_stored_repositories_are_read_once_however_many_are_found(tmp_path, monkeypatch):
    _paths(tmp_path, monkeypatch, 'a', 'b', 'c')
    stored = str(tmp_path / 'C')
    tx = _Tx(SimpleNamespace(entity=entities.Repository(
        id=ids.new_id('repository'), workspace_id=ids.GLOBAL_WORKSPACE,
        project_id=ids.new_id('project'), path=stored, path_key=inspection.path_key(stored))))
    with pytest.raises(W.Conflict) as e:
        W.create_project(tx, actor=None, name='p', root_paths=[str(tmp_path)],
                         walked=W.inspection.search([str(tmp_path)]))
    assert len(e.value.detail['repositories']) == 1 and tx.reads == 1


def test_a_call_that_failed_before_it_spawned_has_no_ledger_row(db, monkeypatch):  # noqa: F811
    def closed():
        raise RuntimeError('database is closed')
    monkeypatch.setattr(OC, 'stop_sentinel', closed)
    caller = FakeCaller('pi', replies={'*': [{'text': '{}'}]})
    got = _ask(_own(db, _actors(db)[0], [caller]))
    assert (got.state, got.attempts, caller.sent) == ('failed', 0, [])
    assert _ledgers(db) == []


def test_the_repository_summaries_never_call_an_unread_tree_clean():
    """worktrees.py gives dirty None when git did not answer; the per-tree row already says '?'."""
    js = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                      'claude_sessions', 'web', 'app.js')
    with open(js, encoding='utf-8') as f:
        text = f.read()
    calls_clean = [ln for ln in text.splitlines() if '>clean</span>' in ln and 'dirty' in ln]
    assert len(calls_clean) == 2 and all('dirty===null?' in ln for ln in calls_clean)
