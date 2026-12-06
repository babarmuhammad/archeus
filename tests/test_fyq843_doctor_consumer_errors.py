"""fyq843 (T-2389 review F6): a locked consumer table is not a schema problem. The schema bit is
for a missing table ('no such'); any other operational error goes to the database bucket."""

import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from archeus.core import doctor as doc
from archeus.core.execution import manager
from archeus.infra.db import connection, migrate


class _Rows:
    def __init__(self, rows):
        self.rows = rows

    def fetchone(self):
        return self.rows[0]

    def __iter__(self):
        return iter(self.rows)


class _Conn:
    def execute(self, sql, *a):
        if 'consumer_cursors' in sql:
            raise sqlite3.OperationalError('database is locked')
        if 'integrity_check' in sql:
            return _Rows([('ok',)])
        if 'MAX(seq)' in sql:
            return _Rows([(0,)])
        return _Rows([])

    def close(self):
        pass


def test_a_locked_consumer_table_is_not_reported_as_a_schema_problem(tmp_path, monkeypatch):
    db = tmp_path / 'archeus.db'
    db.write_bytes(b'')
    hook = tmp_path / 'hook.py'
    hook.write_text('x = 1\n', encoding='utf-8')
    monkeypatch.setattr(connection, 'db_path', lambda: str(db))
    monkeypatch.setattr(connection, 'inspect', lambda path: _Conn())
    monkeypatch.setattr(migrate, 'version', lambda conn: 1)
    monkeypatch.setattr(migrate, 'migrations', lambda: [(1, 'x')])
    monkeypatch.setattr(manager, 'HOOK', str(hook))
    code = doc.doctor()
    assert code & doc.DOCTOR_SCHEMA == 0
