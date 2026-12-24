import datetime as dt
import os
import sqlite3
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from archeus.core import doctor
from archeus.core.application import authorization, graph, world
from archeus.core.application import verification as V
from archeus.core.context import notes
from archeus.core.domain import entities
from archeus.core.knowledge import ingest
from archeus.core.verification import evidence
from archeus.core.verification.worker import VerifyWorker
from archeus.infra.artifacts import store
from archeus.infra.db import connection, migrate


def _link(target, link):
    try:
        os.symlink(target, link)
    except OSError:
        try:
            import _winapi
            _winapi.CreateJunction(target, link)
        except (ImportError, OSError):
            pytest.skip('this account cannot create a symbolic link or a junction')


# ── 9084-A1: an OSError stops one item, not the Core; its own outcome is recorded ──

class _FakeDB:
    class _Ctx:
        def __enter__(self):
            return None

        def __exit__(self, *a):
            return False

    def read(self):
        return self._Ctx()


def test_an_oserror_in_one_item_does_not_stop_the_pass():
    w = VerifyWorker.__new__(VerifyWorker)
    seen = []

    def verify_task(task_id, execution_id):
        seen.append(task_id)
        if task_id == 't1':
            raise OSError('git status could not read the task workspace')
        return True

    w.db = _FakeDB()
    w.plan = lambda conn: [('verify_task', 't1', 'e1'), ('verify_task', 't2', 'e2')]
    w.stopping = lambda: False
    w._verify_task = verify_task
    assert w.pass_once() == {'changed': True, 'did': 'verify_task'}
    assert seen == ['t1', 't2']


def test_an_unreadable_workspace_puts_the_task_to_a_person(monkeypatch):
    w = VerifyWorker.__new__(VerifyWorker)
    calls = []
    w.missions = None
    w._do = lambda command, **kw: calls.append((command, kw))
    monkeypatch.setattr(evidence, 'provenance', lambda e: {})
    t = SimpleNamespace(id='t1', kind='scratch', acceptance=[{'check': 'automatic', 'text': 'x'}])
    e = SimpleNamespace(id='e1', import_revision=None)
    assert w._unreadable(t, e, OSError('boom')) is True
    ((command, kw),) = calls
    assert command is V.start
    assert kw['verifier'] == 'generic_human' and kw['workspace'] is None
    assert kw['criteria'][0]['result'] == 'unknown'


def test_a_check_whose_output_directory_fails_is_an_error_check(monkeypatch, tmp_path):
    monkeypatch.setattr(evidence, 'argv_of', lambda command, workspace: ['prog'])
    monkeypatch.setattr(evidence, 'run_dir', lambda: str(tmp_path))

    class Node:
        def run_check(self, *a, **kw):
            raise OSError('output directory is a file')

    checks = evidence.run_commands(Node(), str(tmp_path), [('test', 'pytest')],
                                   verification_id='v1', timeout_s=5, verifier_version='code')
    assert checks[0]['name'] == 'test: pytest'
    assert checks[0]['result'] == 'error'


# ── 9077-1: a dangling or looping e-stop sentinel is engaged ──

def test_a_dangling_estop_sentinel_counts_as_engaged(monkeypatch, tmp_path):
    target = tmp_path / 'gone'
    target.mkdir()
    link = tmp_path / 'stop'
    _link(str(target), str(link))
    target.rmdir()
    monkeypatch.setattr(authorization.paths, 'stop_sentinel', lambda: str(link))
    assert authorization.estop_armed() is True


def test_no_estop_sentinel_is_not_engaged(monkeypatch, tmp_path):
    monkeypatch.setattr(authorization.paths, 'stop_sentinel', lambda: str(tmp_path / 'stop'))
    assert authorization.estop_armed() is False


# ── 9080-1, 9080-3, 9082-3: notes are strict UTF-8 and a BOM is not part of the text ──

def test_a_cp1252_note_is_refused_not_replaced(monkeypatch):
    monkeypatch.setattr(notes.artifacts, 'get', lambda sha: b'caf\xe9 notes')
    with pytest.raises(ValueError):
        notes.read_notes_strict('a' * 64)


def test_a_bom_is_not_part_of_the_note_text(monkeypatch):
    monkeypatch.setattr(notes.artifacts, 'get', lambda sha: b'\xef\xbb\xbf# Title\nx')
    assert notes.read_notes_strict('a' * 64) == '# Title\nx'


def test_a_bom_note_on_import_is_named_by_its_heading(monkeypatch, tmp_path):
    monkeypatch.setattr(ingest.artifacts, 'put', lambda data: 'a' * 64)
    p = tmp_path / 'sync-2026-05-04.md'
    p.write_bytes(b'\xef\xbb\xbf# Title\nnotes\n')
    assert ingest.read_notes(str(p))['name'] == 'Title'


def test_a_cp1252_note_on_import_is_refused(monkeypatch, tmp_path):
    monkeypatch.setattr(ingest.artifacts, 'put', lambda data: 'a' * 64)
    p = tmp_path / 'sync-2026-05-04.md'
    p.write_bytes(b'caf\xe9 notes\n')
    with pytest.raises(ValueError):
        ingest.read_notes(str(p))


# ── 9078-4: a backslash in a POSIX repository path is part of its label ──

def test_a_posix_repository_label_keeps_its_backslash():
    e = SimpleNamespace(path='/tmp/a\\x')
    assert graph._label('repository', e) == 'a\\x'


def test_a_windows_repository_label_is_its_last_folder():
    e = SimpleNamespace(path='C:\\work\\app')
    assert graph._label('repository', e) == 'app'


# ── 9078-6: the evidence's availability is the store's verified check ──

def test_a_corrupt_artifact_is_not_intact(tmp_path):
    sha = store.put(b'the evidence', home=str(tmp_path))
    assert store.intact(sha, home=str(tmp_path)) is True
    with open(store.path_for(sha, str(tmp_path)), 'wb') as f:
        f.write(b'other bytes')
    assert store.intact(sha, home=str(tmp_path)) is False


def test_a_malformed_artifact_address_is_not_intact(tmp_path):
    assert store.intact('not-a-sha', home=str(tmp_path)) is False


# ── 9084-4: a project's commands are found through a symlinked repository root ──

def test_commands_are_found_through_a_symlinked_repository(monkeypatch, tmp_path):
    real = tmp_path / 'real'
    real.mkdir()
    link = tmp_path / 'link'
    _link(str(real), str(link))
    other = tmp_path / 'other'
    other.mkdir()
    repos = [SimpleNamespace(entity=SimpleNamespace(id='r0', path=str(other), removed_at=None)),
             SimpleNamespace(entity=SimpleNamespace(id='r1', path=str(link), removed_at=None))]

    def where(conn, cls, **eq):
        if cls is entities.Repository:
            return repos
        return [SimpleNamespace(entity=SimpleNamespace(
            state='COMPLETED', test_commands=['pytest'], build_commands=[]))]

    monkeypatch.setattr(evidence.rows, 'where', where)
    assert evidence.commands(None, 'p1', str(real)) == (('pytest',), ())


# ── 9084-5: a relative project root is refused at create time ──

def test_a_relative_project_root_is_refused(monkeypatch):
    monkeypatch.setattr(world.inspection, 'discover', lambda roots: pytest.fail('not reached'))
    with pytest.raises(ValueError, match='is not absolute'):
        world.create_project(None, actor=None, name='p', root_paths=['app'])


# ── 9080-2, 9080-7, 9080-10: doctor reads what it can and names what it cannot ──

def test_a_naive_doctor_time_is_refused():
    with pytest.raises(ValueError):
        doctor.doctor(now=dt.datetime(2026, 1, 1))


def test_an_unopenable_database_is_a_finding_not_a_traceback(monkeypatch, tmp_path):
    db = tmp_path / 'archeus.db'
    db.write_bytes(b'')
    monkeypatch.setattr(connection, 'db_path', lambda: str(db))

    def inspect(path):
        raise ValueError('a home path with a lone surrogate')

    monkeypatch.setattr(connection, 'inspect', inspect)
    code = doctor.doctor(now=dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc))
    assert code & doctor.DOCTOR_DB


def test_a_missing_table_is_a_schema_finding_and_the_other_checks_run(monkeypatch, tmp_path):
    db = tmp_path / 'archeus.db'
    with sqlite3.connect(str(db)) as c:
        c.execute('CREATE TABLE events (seq INTEGER)')
        c.execute('INSERT INTO events VALUES (1)')
    monkeypatch.setattr(connection, 'db_path', lambda: str(db))
    monkeypatch.setattr(connection, 'inspect', lambda path: sqlite3.connect(path))
    monkeypatch.setattr(migrate, 'version', lambda conn: migrate.migrations()[-1][0])
    code = doctor.doctor(now=dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc))
    assert code & doctor.DOCTOR_SCHEMA
    assert not code & doctor.DOCTOR_DB
