"""archeus/infra/db/connection.py and migrate.py, eventlog/outbox.py, artifacts/store.py and
discovery.py: the database opened on a file that is not SQLite, read-only, or at a schema
this code does not know; the migration numbering; a cursor far past the log; a large
blob; the Core record files that are read as untrusted text. SQLite files live under
tmp_path only; no process, socket or network is used."""

import hashlib
import json
import os
import sqlite3

import pytest

from archeus.infra import discovery
from archeus.infra.artifacts import store
from archeus.infra.db import connection, migrate
from archeus.infra.eventlog import outbox

NOT_ROOT = pytest.mark.skipif(hasattr(os, 'geteuid') and os.geteuid() == 0,
                              reason='root ignores file permissions')


def _migrated(tmp_path):
    path = str(tmp_path / 'archeus.db')
    conn = connection.connect(path)
    migrate.migrate(conn)
    return path, conn


# ── db/connection.py: the file as it is on disk ────────────────────────────

def test_a_read_only_open_of_a_missing_file_fails_and_creates_nothing(tmp_path):
    path = str(tmp_path / 'absent.db')
    with pytest.raises(sqlite3.Error):
        connection.connect(path, readonly=True)
    assert not os.path.exists(path)


def test_a_write_open_of_a_file_that_is_not_sqlite_fails_and_leaves_its_bytes(tmp_path):
    path = tmp_path / 'notes.db'
    junk = b'this is not a database\n' * 200
    path.write_bytes(junk)
    with pytest.raises(sqlite3.DatabaseError):
        connection.connect(str(path))
    assert path.read_bytes() == junk


@NOT_ROOT
@pytest.mark.xfail(strict=False, reason='policy: connection.py:64-87 connect(): a write open of a '
                                       'read-only database file succeeds because WAL is already '
                                       'set; the refusal comes only at the first write. Fail at '
                                       'open or accept it is the owner\'s call')
def test_a_write_open_of_a_read_only_database_fails_with_sqlite_error(tmp_path):
    path, conn = _migrated(tmp_path)
    conn.close()
    os.chmod(path, 0o444)
    try:
        with pytest.raises(sqlite3.Error):
            connection.connect(path)
    finally:
        os.chmod(path, 0o644)


@NOT_ROOT
def test_a_write_on_a_read_only_database_is_refused_at_the_first_write(tmp_path):
    path, conn = _migrated(tmp_path)
    conn.close()
    os.chmod(path, 0o444)
    try:
        rw = connection.connect(path)
        try:
            with pytest.raises(sqlite3.OperationalError):
                rw.execute("INSERT INTO sqlite_sequence (name, seq) VALUES ('x', 1)")
        finally:
            rw.close()
    finally:
        os.chmod(path, 0o644)


@NOT_ROOT
def test_a_read_open_of_a_read_only_database_reads_its_schema(tmp_path):
    path, conn = _migrated(tmp_path)
    conn.close()
    os.chmod(path, 0o444)
    try:
        ro = connection.connect(path, readonly=True)
        try:
            assert migrate.version(ro) == migrate.migrations()[-1][0]
            with pytest.raises(sqlite3.OperationalError):
                ro.execute("INSERT INTO sqlite_sequence (name, seq) VALUES ('x', 1)")
        finally:
            ro.close()
    finally:
        os.chmod(path, 0o644)


# ── db/migrate.py: the numbering and the version the file claims ───────────

def test_a_gap_in_the_migration_numbers_refuses_the_whole_set(tmp_path):
    (tmp_path / '0001_a.sql').write_text('CREATE TABLE a (x);\n', encoding='utf-8')
    (tmp_path / '0003_c.sql').write_text('CREATE TABLE c (x);\n', encoding='utf-8')
    with pytest.raises(migrate.MigrationError, match='no gap'):
        migrate.migrations(str(tmp_path))


def test_a_negative_schema_version_is_refused_and_applies_nothing(tmp_path):
    path = str(tmp_path / 'archeus.db')
    conn = connection.connect(path)
    conn.execute('PRAGMA user_version = -1')
    with pytest.raises(migrate.MigrationError, match='schema -1'):
        migrate.migrate(conn)
    assert migrate.version(conn) == -1
    assert conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall() == []
    conn.close()


# ── eventlog/outbox.py: a cursor the log never assigned ────────────────────

def test_a_cursor_far_past_the_head_is_ahead_not_an_integer_overflow(tmp_path):
    _path, conn = _migrated(tmp_path)
    try:
        with pytest.raises(outbox.CursorExpired) as got:
            outbox.rows_after(conn, 2 ** 70)
        assert got.value.reason == 'ahead'
    finally:
        conn.close()


# ── artifacts/store.py: a blob of real size ────────────────────────────────

def test_a_five_mebibyte_blob_round_trips_under_its_own_digest(tmp_path):
    data = bytes(range(256)) * (5 * 1024 * 4)
    sha = store.put(data, home=str(tmp_path))
    assert sha == hashlib.sha256(data).hexdigest()
    assert store.get(sha, home=str(tmp_path)) == data


# ── discovery.py: the record files are untrusted text ──────────────────────

def _write_core_json(text):
    discovery.ensure_run_dir()
    with open(discovery.core_json_path(), 'w', encoding='utf-8', newline='') as f:
        f.write(text)


def test_a_discovery_record_with_a_byte_order_mark_is_unreadable_not_guessed(archeus_home):
    _write_core_json('﻿' + json.dumps({'pid': 7, 'port': 9001, 'create_time': 1}))
    assert discovery.read_core_json() is None


def test_a_discovery_record_naming_a_nan_pid_is_unreadable(archeus_home):
    _write_core_json('{"pid": NaN, "port": 9001, "create_time": 1}')
    assert discovery.read_core_json() is None


def test_a_discovery_record_whose_port_is_a_float_is_unreadable(archeus_home):
    _write_core_json(json.dumps({'pid': 7, 'port': 9001.0, 'create_time': 1}))
    assert discovery.read_core_json() is None


def test_a_discovery_record_with_a_boolean_pid_is_unreadable(archeus_home):
    _write_core_json(json.dumps({'pid': True, 'port': 9001, 'create_time': 1}))
    assert discovery.read_core_json() is None


def test_writing_a_discovery_record_over_a_directory_fails_at_once_with_no_wait(archeus_home):
    discovery.ensure_run_dir()
    os.makedirs(discovery.core_json_path(), exist_ok=True)
    with pytest.raises(OSError, match='could not write'):
        discovery.write_core_json({'pid': 7, 'port': 9001, 'create_time': 1}, retry_s=0)


def test_removing_a_discovery_record_that_is_absent_is_not_an_error(archeus_home):
    discovery.remove_core_json()
    discovery.remove_core_json()
    assert not os.path.exists(discovery.core_json_path())
