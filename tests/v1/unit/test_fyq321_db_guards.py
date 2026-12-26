"""fyq321 (triage r53 T-9011.1, .2, .4, .8): database guards.

T-9011.1 (pin, already holds): a keyed repeat by another actor is a conflict, because the
actor is a command argument and the request hash covers it. Pinned so it stays so.
T-9011.2: a backup snapshot and its folder are created private (0700 folder, 0600
file) on POSIX; the umask used to decide.
T-9011.4: a column name read from a database file is checked before it goes into a
PRAGMA statement.
T-9011.8: an idempotency key longer than 128 characters is refused at submit.
"""

import os
import sqlite3
import sys

import pytest

from archeus.core.domain.values import Ref
from archeus.infra.db import backup, connection, migrate, rows, writer

POSIX = pytest.mark.skipif(sys.platform == 'win32', reason='POSIX modes only')


def _open(path):
    conn = connection.connect(path)
    migrate.migrate(conn)
    return conn


@POSIX
def test_backup_folder_and_file_are_private(tmp_path):
    src = sqlite3.connect(':memory:')
    src.execute('CREATE TABLE t (a INTEGER)')
    dest = tmp_path / 'new-dir' / 'snap.db'
    backup.backup(src, str(dest))
    assert os.stat(dest).st_mode & 0o077 == 0
    assert os.stat(dest.parent).st_mode & 0o077 == 0
    src.close()


def test_columns_refuses_a_name_that_is_not_an_identifier(tmp_path):
    conn = sqlite3.connect(str(tmp_path / 'c.db'))
    conn.execute('CREATE TABLE t ("x = 1 OR 1" INTEGER)')
    with pytest.raises(ValueError):
        rows.columns(conn, 't')
    conn.close()


def test_columns_lists_plain_identifiers(tmp_path):
    conn = sqlite3.connect(str(tmp_path / 'c.db'))
    conn.execute('CREATE TABLE t (a INTEGER, b_2 TEXT)')
    assert rows.columns(conn, 't') == ('a', 'b_2')
    conn.close()


def test_submit_refuses_an_overlong_idempotency_key(tmp_path):
    def noop():
        return None

    w = writer.Writer(lambda: _open(str(tmp_path / 'db.sqlite')))
    try:
        with pytest.raises(ValueError):
            w.submit(noop, {}, idempotency_key='k' * 10000)
    finally:
        w.close()


def test_keyed_repeat_by_another_actor_is_a_conflict():
    # pin: the actor is a command argument, so the request hash already separates two
    # actors; a stored row for actor A is never served to B
    a = Ref('principal', 'p_' + 'a' * 20)
    b = Ref('principal', 'p_' + 'b' * 20)
    assert writer.request_hash('x.y', {'actor': a}) != writer.request_hash('x.y', {'actor': b})
