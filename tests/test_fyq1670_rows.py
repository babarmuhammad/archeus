"""fyq1670 (owner Q407 and Q413; triage-qwen-T-9687-plus row T-9884 #2 and the fyq1667 note).

Q407: a repository's stored path_key is a portable form of its real path: case and separator
spellings of one directory give one key, and creating a project compares that stored key.
Q413: a persistent OSError reading an inspection payload is retried on the backoff schedule,
not on every 10 s poll, and the read is not repeated inside the window.
"""

import os
from types import SimpleNamespace

import pytest

from archeus.core.application import world as W
from archeus.core.domain import entities, ids
from archeus.core.world import inspection
from archeus.core.world.worker import backoff
from archeus.infra.artifacts import store as artifacts
from v1.unit.test_gaps_core_world_worker import rig  # noqa: F401 (rig fixture)


def _spellings(p):
    out = {p, p.upper(), p.lower(), p.replace(os.sep, '/')}
    return out


def test_one_directory_has_one_portable_key_for_every_case_and_separator_spelling(tmp_path):
    d = tmp_path / 'Repo'
    d.mkdir()
    keys = {inspection.portable_key(s) for s in _spellings(str(d))}
    assert len(keys) == 1


def test_create_project_refuses_a_second_spelling_of_a_stored_repository(tmp_path, monkeypatch):
    d = tmp_path / 'Repo'
    d.mkdir()
    stored = str(d)
    other = stored.replace(os.sep, '/').upper()
    repo = entities.Repository(id=ids.new_id('repository'), workspace_id=ids.GLOBAL_WORKSPACE,
                               project_id=ids.new_id('project'), path=stored,
                               path_key=inspection.portable_key(stored))
    tx = _Tx(SimpleNamespace(entity=repo))
    monkeypatch.setattr(W.inspection, 'discover', lambda roots: [(other, 'repo')])
    with pytest.raises(W.Conflict) as e:
        W.create_project(tx, actor=None, name='again', root_paths=[other],
                         walked=W.inspection.search([other]))
    assert e.value.detail['repositories'][0]['repository_id'] == repo.id


class _Tx:
    def __init__(self, *rows):
        self.rows = list(rows)

    def where(self, cls, **eq):
        return [r for r in self.rows if isinstance(r.entity, cls)
                and all(getattr(r.entity, k) == v for k, v in eq.items())]


def test_a_persistent_payload_read_error_is_retried_once_per_backoff_window(rig, monkeypatch):
    r = rig.register('denied')
    rig.worker.pass_once()
    rig.run(W.declare_constraint, project_id=r.project_id, statement='ghost module',
            kind='module_exists', spec={'path': 'app/ghost.py'})
    reads = []

    def denied(sha, home=None):
        reads.append(sha)
        raise OSError('permission denied')
    monkeypatch.setattr(artifacts, 'get', denied)
    rig.worker.pass_once()
    rig.worker.pass_once()
    assert len(reads) == 1
    rig.worker.clock.skipped += backoff(1) + 1
    rig.worker.pass_once()
    assert len(reads) == 2


def test_a_row_stored_under_the_old_key_still_conflicts_with_another_spelling(tmp_path, monkeypatch):
    d = tmp_path / 'Legacy'
    d.mkdir()
    stored = str(d)
    other = stored.replace(os.sep, '/').upper()
    old_key = os.path.realpath(os.path.abspath(stored))
    repo = entities.Repository(id=ids.new_id('repository'), workspace_id=ids.GLOBAL_WORKSPACE,
                               project_id=ids.new_id('project'), path=stored, path_key=old_key)
    tx = _Tx(SimpleNamespace(entity=repo))
    monkeypatch.setattr(W.inspection, 'discover', lambda roots: [(other, 'repo')])
    with pytest.raises(W.Conflict) as e:
        W.create_project(tx, actor=None, name='again', root_paths=[other],
                         walked=W.inspection.search([other]))
    assert e.value.detail['repositories'][0]['repository_id'] == repo.id
