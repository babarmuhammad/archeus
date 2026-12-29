"""fyq1662 (owner Q398): `_store_inputs` reads the workdir of every Execution, ended ones
too (K1), from SQL only: no Execution entity is decoded for it. Each test is a red test on
the code before the fix.
"""

import sqlite3
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from archeus.core.domain import entities
from archeus.core.execution import manager as M
from archeus.infra.db import rows


@pytest.fixture
def conn():
    c = sqlite3.connect(':memory:')
    c.execute('CREATE TABLE executions (id TEXT PRIMARY KEY, state TEXT, body TEXT)')
    for eid, state, workdir in (('e1', 'ENDED', '/w/ended'), ('e2', 'RUNNING', '/w/live'),
                                ('e3', 'ENDED', '')):
        c.execute('INSERT INTO executions VALUES (?, ?, ?)',
                  (eid, state, '{"workdir": "%s"}' % workdir))
    yield c
    c.close()


def test_json_field_reads_one_field_of_every_row_oldest_first(conn):
    assert rows.json_field(conn, entities.Execution, 'workdir') == ['/w/ended', '/w/live', '']


def test_store_inputs_keeps_ended_workdirs_and_decodes_no_execution(conn, monkeypatch):
    real_decode = rows.decode

    def spy(cls, record):
        if cls is entities.Execution:
            pytest.fail('_store_inputs decoded an Execution row')
        return real_decode(cls, record)

    monkeypatch.setattr(rows, 'decode', spy)
    monkeypatch.setattr(rows, 'get', lambda r, cls, i: SimpleNamespace(
        entity=SimpleNamespace(project_id='P')))

    @contextmanager
    def read():
        yield conn

    fake = SimpleNamespace(db=SimpleNamespace(read=read))
    project, workdirs = M.ExecutionManager._store_inputs(fake, SimpleNamespace(mission_id='m1'))
    assert project == 'P'
    assert workdirs == ['/w/ended', '/w/live']
