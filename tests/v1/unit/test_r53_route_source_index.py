"""Card 206 (round 53): route_decisions carries source_kind and source_id as
indexed columns. Migration 0019 backfills them from the body; rows.encode keeps
them current; `why` finds a decision by its source through the index.
"""
import dataclasses
import json
import os
import shutil
import sqlite3

from archeus.core.application import conversation as C
from archeus.core.domain import entities, ids
from archeus.core.domain.values import Ref
from archeus.infra.db import migrate, rows

STAMP = '2026-11-24T00:00:00Z'


def _schema_at(tmp_path, upto):
    d = tmp_path / ('v%d' % upto)
    d.mkdir()
    for v, f, _sql in migrate.migrations():
        if v <= upto:
            shutil.copy(os.path.join(migrate.MIGRATIONS_DIR, f), str(d / f))
    return str(d)


def _conn(tmp_path):
    conn = sqlite3.connect(str(tmp_path / 'archeus.db'), isolation_level=None)
    conn.row_factory = sqlite3.Row
    return conn


def _insert_v18(conn, rid, body):
    conn.execute('INSERT INTO route_decisions (id, version, created_at, updated_at, '
                 'created_by, updated_by, body) VALUES (?, 1, ?, ?, ?, ?, ?)',
                 (rid, STAMP, STAMP, 'p1', 'p1', body))


def test_migration_19_backfills_source_and_a_rerun_changes_nothing(tmp_path):
    conn = _conn(tmp_path)
    assert migrate.migrate(conn, directory=_schema_at(tmp_path, 18)) == 18
    _insert_v18(conn, 'rd_task', json.dumps({'source': {'kind': 'task', 'id': 'task_1'}}))
    _insert_v18(conn, 'rd_mission', json.dumps({'source': {'kind': 'mission', 'id': 'm_9'}}))
    _insert_v18(conn, 'rd_none', json.dumps({'source': None}))
    _insert_v18(conn, 'rd_bare', json.dumps({'explanation': 'no source key'}))
    _insert_v18(conn, 'rd_corrupt', '{not json')

    assert migrate.migrate(conn) == 19
    assert migrate.version(conn) == 19 == migrate.migrations()[-1][0]
    got = {r[0]: (r[1], r[2]) for r in conn.execute(
        'SELECT id, source_kind, source_id FROM route_decisions')}
    assert got == {'rd_task': ('task', 'task_1'), 'rd_mission': ('mission', 'm_9'),
                   'rd_none': (None, None), 'rd_bare': (None, None),
                   'rd_corrupt': (None, None)}
    indexes = {r[1] for r in conn.execute('PRAGMA index_list(route_decisions)')}
    assert 'route_decisions_by_source' in indexes

    conn.execute("UPDATE route_decisions SET source_kind = 'kept' WHERE id = 'rd_task'")
    assert migrate.migrate(conn) == 19
    assert conn.execute("SELECT source_kind FROM route_decisions WHERE id = 'rd_task'"
                        ).fetchone()[0] == 'kept'


def test_encode_fills_the_source_columns_of_a_route_decision():
    cols = ('id', 'purpose', 'source_kind', 'source_id')
    rd = entities.RouteDecision(id=ids.new_id('route_decision'),
                                subject=Ref('archeus_call', 'chat'), source=Ref('task', 'task_1'))
    promoted, body = rows.encode(rd, cols)
    assert (promoted['source_kind'], promoted['source_id']) == ('task', 'task_1')
    assert json.loads(body)['source'] == {'kind': 'task', 'id': 'task_1'}

    moved = dataclasses.replace(rd, source=Ref('mission', 'm_2'))
    promoted, _body = rows.encode(moved, cols)
    assert (promoted['source_kind'], promoted['source_id']) == ('mission', 'm_2')

    bare = dataclasses.replace(rd, source=None)
    promoted, _body = rows.encode(bare, cols)
    assert (promoted['source_kind'], promoted['source_id']) == (None, None)


def test_encode_leaves_the_source_columns_out_before_migration_19():
    rd = entities.RouteDecision(id=ids.new_id('route_decision'),
                                subject=Ref('archeus_call', 'chat'), source=Ref('task', 'task_1'))
    promoted, _body = rows.encode(rd, ('id', 'purpose'))
    assert set(promoted) == {'id', 'purpose'}


class _Tx:
    """The two methods of the application transaction that `_why` uses, over a real connection."""

    def __init__(self, conn):
        self.conn = conn
        self.where_calls = []

    def get(self, cls, entity_id):
        return rows.get(self.conn, cls, entity_id)

    def where(self, cls, **eq):
        self.where_calls.append(eq)
        return rows.where(self.conn, cls, **eq)


def _insert_decision(conn, rd):
    promoted, body = rows.encode(rd, rows.columns(conn, 'route_decisions'))
    values = dict(promoted, version=1, created_at=STAMP, updated_at=STAMP,
                  created_by='p1', updated_by='p1', body=body)
    conn.execute('INSERT INTO route_decisions (%s) VALUES (%s)' % (
        ', '.join(values), ', '.join('?' * len(values))), tuple(values.values()))


def test_why_finds_a_decision_by_source_through_the_index(tmp_path, monkeypatch):
    conn = _conn(tmp_path)
    migrate.migrate(conn)
    for i in range(30):
        _insert_decision(conn, entities.RouteDecision(
            id=ids.new_id('route_decision'), subject=Ref('archeus_call', 'chat'),
            source=Ref('task', 'task_%02d' % i), explanation='about %d' % i))
    hit = ids.new_id('route_decision')
    _insert_decision(conn, entities.RouteDecision(
        id=hit, subject=Ref('archeus_call', 'chat'), source=Ref('task', 'task_7'),
        explanation='the one for task_7'))

    decoded = []
    real_decode = rows.decode

    def counting(cls, rec):
        decoded.append(rec['id'])
        return real_decode(cls, rec)
    monkeypatch.setattr(rows, 'decode', counting)

    tx = _Tx(conn)
    text, rid = C._why(tx, {'kind': 'task', 'id': 'task_7'})
    assert (text, rid) == ('the one for task_7', hit)
    assert tx.where_calls == [{'source_id': 'task_7'}]
    assert decoded == [hit], 'only the matching row may be decoded, not the whole table'

    plan = conn.execute("EXPLAIN QUERY PLAN SELECT id FROM route_decisions WHERE source_id = ?",
                        ('task_7',)).fetchall()
    assert any('route_decisions_by_source' in r[-1] for r in plan), plan
