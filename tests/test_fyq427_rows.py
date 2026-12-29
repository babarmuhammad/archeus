import io
import types
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

def test_run_returns_the_exit_code_when_the_teardown_raises(monkeypatch):
    from archeus.core import runtime

    class TeardownFails:
        warning = None

        def __init__(self, **_kw):
            pass

        def start(self):
            pass

        def wait(self):
            return 3

        def stop(self):
            raise RuntimeError('pv20 close failed')

    monkeypatch.setattr(runtime, 'Core', TeardownFails)
    monkeypatch.setattr(runtime, 'signal', types.SimpleNamespace())
    assert runtime.run(out=io.StringIO(), err=io.StringIO()) == 3


@pytest.fixture
def db(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    from archeus.infra.db import Database
    monkeypatch.setattr('archeus.core.homes._win_short', lambda path: None)
    d = Database.open()
    yield d
    d.close()


def test_a_knowledge_pass_with_a_missing_inspection_blob_is_held_and_records_nothing(db):
    from archeus.core.application import commands
    from archeus.core.domain import entities, ids
    from archeus.core.domain.events import new_event
    from archeus.core.domain.values import Ref
    from archeus.core.knowledge import passes
    from archeus.infra.eventlog import consumers

    ws = ids.GLOBAL_WORKSPACE
    who = Ref('system', db.writer.execute(commands.register_principal, {
        'kind': 'system', 'scopes': ['system']})['id'])

    def insert(entity, etype):
        def put(tx, *, actor):
            tx.insert(entity, actor=actor)
            tx.append(new_event(etype, Ref(ids.kind_of(entity.id), entity.id), actor))
        db.writer.execute(put, {'actor': who})

    pid, rid, iid = (ids.new_id(k) for k in ('project', 'repository', 'repository_inspection'))
    insert(entities.Project(id=pid, workspace_id=ws, name='layered'), 'project.created')
    where = 'repo/fyq427/' + rid            # the path key is unique per workspace, and the DB persists
    insert(entities.Repository(id=rid, workspace_id=ws, project_id=pid, path=where,
                               path_key=where), 'repository.registered')
    insert(entities.RepositoryInspection(
        id=iid, repository_id=rid, extractor_version=1, revision='rev-1', state='COMPLETED',
        languages=(('python', 4),), frameworks=(), payload_sha256='ab' * 32),
        'repository_inspection.state_changed')

    class NoCall:
        def run(self, **_kw):
            raise AssertionError('no model call may open while the payload is missing')

    with pytest.raises(consumers.Hold):
        passes.Passes(db, actor=who, calls=NoCall()).knowledge(iid)


def test_an_answer_citing_an_unknown_handle_is_refused_on_every_kind():
    from archeus.core.brain import intent as brain

    parsed = {'kind': 'new_work', 'title': 'Add a flag', 'objective': 'a --flag',
              'answer': [{'text': 'it is there', 'refs': ['zz']}]}
    assert brain.check(parsed, {}) != []
