"""Gap probes for archeus/infra/db (writer.py, connection.py, migrate.py, rows.py) and
archeus/infra/search/bm25.py, on real SQLite files under tmp_path.

Passing probes pin edge behaviour that no existing gap file asserts: a command that
fails after two writes, a result JSON cannot carry, a lone surrogate that fails one
command and not the writer, NUL and two-megabyte text, values that look like SQL,
foreign keys and WAL as stored in the file, relative and unusable database paths, a
read-only file, a migration that fails on its second statement, a corrupt file, a
JSON body that is not an object, and bm25 on NUL, surrogates and a long document.

The four strict xfails are source defects: connection.py:69, connection.py:74,
migrate.py:45-49 and rows.py:93.

Already covered elsewhere, so not repeated here: busy BEGIN and idempotency TTL
(test_gaps_infra_db_writer.py), shutdown and cancellation (test_gaps24_db_writer_a.py),
the splitter, backup hook and too-new schema (test_gaps3_infra_db_migrate.py), pragmas,
WAL refusal and inspect() (test_gaps_infra_db_connection.py), missing columns, NULL
promoted columns and corrupt body text (test_gaps_infra_db_rows.py), and the empty,
zero-length and non-string bm25 cases (test_gaps_infra_search_bm25.py).
"""

import json
import os
import sqlite3

import pytest

from archeus.core.domain import entities, ids
from archeus.infra.db import connection, migrate, rows, writer
from archeus.infra.search import bm25

WAIT = 10
INSERT_KEY = ('INSERT INTO idempotency_keys (key, command, actor, request_hash, response, '
              'created_at) VALUES (?, ?, ?, ?, ?, ?)')
BIG = 2_000_000


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    path = str(tmp_path / 'probe.db')
    conn = connection.connect(path)
    migrate.migrate(conn)
    conn.close()
    return path


@pytest.fixture
def wr(db_path):
    w = writer.Writer(lambda: connection.connect(db_path))
    yield w
    w.close(timeout=WAIT)


def _put(tx, key, response='{}'):
    tx.execute(INSERT_KEY, (key, 'probe', '', 'h', response, tx.now))


def _count(path, sql, params=()):
    c = connection.connect(path, readonly=True)
    try:
        return c.execute(sql, params).fetchone()[0]
    finally:
        c.close()


def _dir(tmp_path, name, files):
    d = tmp_path / name
    d.mkdir()
    for fname, sql in files.items():
        (d / fname).write_text(sql, encoding='utf-8')
    return str(d)


def _tables(conn):
    return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}


def _record(path, body, rid='row'):
    c = connection.connect(str(path))
    try:
        c.execute('CREATE TABLE m (id TEXT PRIMARY KEY, body TEXT, version INTEGER, '
                  'created_at TEXT, updated_at TEXT, created_by TEXT, updated_by TEXT)')
        c.execute('INSERT INTO m VALUES (?, ?, 1, ?, ?, ?, ?)', (rid, body, 't', 't', 'p', 'p'))
        return c.execute('SELECT * FROM m').fetchone()
    finally:
        c.close()


def _mission(**kw):
    return entities.Mission(id=ids.new_id('mission'), workspace_id=ids.GLOBAL_WORKSPACE,
                            title=kw.pop('title', 'M'), objective='o', **kw)


# ── writer: a command's rows are all-or-nothing on the real writer thread ────

def _two_rows_then_fail(tx):
    _put(tx, 'k1')
    _put(tx, 'k2')
    raise ValueError('fails after the first two rows')


def _two_rows(tx):
    _put(tx, 'k1')
    _put(tx, 'k2')
    return 'ok'


def _write_then_return_a_set(tx):
    _put(tx, 'k3')
    return {1, 2}


def _write_lone_surrogate(tx):
    _put(tx, 'bad\ud800')


def _write_ok(tx):
    _put(tx, 'after')
    return 'still up'


def _store_nul_and_huge(tx):
    _put(tx, 'nul\x00key', response=json.dumps({'text': 'x' * BIG}))


def _bound_as_data(tx):
    _put(tx, "x'); DROP TABLE idempotency_keys; --")


def _revoke_for(tx, principal):
    return tx.revoke_tokens(principal)


def test_a_command_that_fails_after_two_writes_commits_neither(wr, db_path):
    with pytest.raises(ValueError, match='fails after the first two rows'):
        wr.execute(_two_rows_then_fail, timeout=WAIT)
    assert _count(db_path, "SELECT count(*) FROM idempotency_keys "
                           "WHERE key IN ('k1', 'k2')") == 0


def test_a_command_that_succeeds_after_two_writes_commits_both(wr, db_path):
    assert wr.execute(_two_rows, timeout=WAIT) == 'ok'
    assert _count(db_path, "SELECT count(*) FROM idempotency_keys "
                           "WHERE key IN ('k1', 'k2')") == 2


def test_a_result_json_cannot_carry_rolls_the_whole_command_back(wr, db_path):
    with pytest.raises(TypeError, match='not JSON-serialisable'):
        wr.execute(_write_then_return_a_set, timeout=WAIT)
    assert _count(db_path, "SELECT count(*) FROM idempotency_keys WHERE key = 'k3'") == 0


def test_a_lone_surrogate_fails_its_command_and_not_the_writer(wr, db_path):
    with pytest.raises(UnicodeEncodeError):
        wr.execute(_write_lone_surrogate, timeout=WAIT)
    assert _count(db_path, "SELECT count(*) FROM idempotency_keys WHERE key LIKE 'bad%'") == 0
    assert wr.execute(_write_ok, timeout=WAIT) == 'still up'


def test_a_nul_in_a_key_and_two_megabytes_of_response_round_trip(wr, db_path):
    wr.execute(_store_nul_and_huge, timeout=WAIT)
    c = connection.connect(db_path, readonly=True)
    try:
        key, response = c.execute(
            "SELECT key, response FROM idempotency_keys WHERE key LIKE 'nul%'").fetchone()
    finally:
        c.close()
    assert key == 'nul\x00key'
    assert json.loads(response)['text'] == 'x' * BIG


def test_a_value_that_looks_like_sql_is_stored_as_data(wr, db_path):
    wr.execute(_bound_as_data, timeout=WAIT)
    assert _count(db_path, 'SELECT count(*) FROM idempotency_keys WHERE key = ?',
                  ("x'); DROP TABLE idempotency_keys; --",)) == 1


def test_a_principal_id_that_looks_like_sql_revokes_nothing(wr, db_path):
    assert wr.execute(_revoke_for, {'principal': "' OR '1'='1"}, timeout=WAIT) == 0
    assert _count(db_path, 'SELECT count(*) FROM tokens') == 0


# ── connection: the pragmas as stored and enforced, and the path it is given ──

def test_foreign_keys_are_enforced_on_the_write_connection(tmp_path):
    c = connection.connect(str(tmp_path / 'fk.db'))
    try:
        c.execute('CREATE TABLE parent (id TEXT PRIMARY KEY)')
        c.execute('CREATE TABLE child (pid TEXT REFERENCES parent (id))')
        assert c.execute('PRAGMA foreign_keys').fetchone()[0] == 1
        with pytest.raises(sqlite3.IntegrityError):
            c.execute("INSERT INTO child (pid) VALUES ('nobody')")
    finally:
        c.close()


def test_wal_mode_is_stored_in_the_file_for_the_next_opener(tmp_path):
    path = str(tmp_path / 'wal.db')
    connection.connect(path).close()
    plain = sqlite3.connect(path)
    try:
        assert plain.execute('PRAGMA journal_mode').fetchone()[0] == 'wal'
    finally:
        plain.close()


def test_a_relative_path_opens_beside_the_working_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    c = connection.connect('rel.db')
    c.execute('CREATE TABLE t (x)')
    c.close()
    assert (tmp_path / 'rel.db').is_file()


@pytest.mark.parametrize('readonly', [False, True], ids=['write', 'read'])
def test_a_directory_as_the_database_path_is_refused_and_nothing_is_written(tmp_path, readonly):
    target = tmp_path / 'a-folder'
    target.mkdir()
    with pytest.raises(sqlite3.OperationalError):
        connection.connect(str(target), readonly=readonly)
    assert list(target.iterdir()) == []


@pytest.mark.parametrize('readonly', [False, True], ids=['write', 'read'])
def test_a_database_path_in_a_missing_folder_is_refused_and_creates_no_folder(tmp_path, readonly):
    with pytest.raises(sqlite3.OperationalError):
        connection.connect(str(tmp_path / 'no-such-folder' / 'a.db'), readonly=readonly)
    assert not (tmp_path / 'no-such-folder').exists()


def _write_once(path):
    c = connection.connect(path)
    try:
        c.execute('CREATE TABLE u (x)')
    finally:
        c.close()


def test_a_write_to_a_read_only_database_file_fails_and_leaves_it_unchanged(tmp_path):
    path = tmp_path / 'ro.db'
    _write_once(str(path))
    before = path.read_bytes()
    path.chmod(0o444)
    try:
        if os.access(path, os.W_OK):
            pytest.skip('this account ignores the read-only bit on this platform')
        with pytest.raises((sqlite3.Error, RuntimeError)):
            _write_once(str(path))
        assert path.read_bytes() == before
    finally:
        path.chmod(0o644)


def test_connect_refuses_a_corrupt_file_with_a_database_error(tmp_path):
    path = tmp_path / 'corrupt.db'
    path.write_bytes(b'not a sqlite file at all' * 200)
    with pytest.raises(sqlite3.DatabaseError):
        connection.connect(str(path))


# ── migrate: a run is applied once, a failure leaves the version where it was ──

def test_a_second_run_applies_nothing_twice(tmp_path):
    d = _dir(tmp_path, 'm', {'0001_init.sql': 'CREATE TABLE t (x INTEGER);\n',
                             '0002_seed.sql': 'INSERT INTO t (x) VALUES (1);\n'})
    c = connection.connect(str(tmp_path / 'twice.db'))
    try:
        assert migrate.migrate(c, directory=d) == 2
        assert migrate.migrate(c, directory=d) == 2
        assert c.execute('SELECT count(*) FROM t').fetchone()[0] == 1
        assert migrate.version(c) == 2
    finally:
        c.close()


def test_a_migration_that_fails_on_its_second_statement_leaves_no_trace(tmp_path):
    d = _dir(tmp_path, 'm', {
        '0001_init.sql': 'CREATE TABLE a (x);\n',
        '0002_broken.sql': 'CREATE TABLE b (x);\nINSERT INTO nosuch (x) VALUES (1);\n'})
    c = connection.connect(str(tmp_path / 'half.db'))
    try:
        with pytest.raises(migrate.MigrationError, match='0002_broken.sql failed'):
            migrate.migrate(c, directory=d)
        assert migrate.version(c) == 1
        assert _tables(c) >= {'a'}
        assert 'b' not in _tables(c)
    finally:
        c.close()


def test_a_corrupt_file_is_reported_and_never_rewritten(tmp_path):
    path = tmp_path / 'corrupt.db'
    path.write_bytes(b'not a sqlite file at all' * 200)
    before = path.read_bytes()
    d = _dir(tmp_path, 'm', {'0001_init.sql': 'CREATE TABLE a (x);\n'})
    c = sqlite3.connect(str(path), isolation_level=None)
    try:
        with pytest.raises(sqlite3.DatabaseError):
            migrate.migrate(c, directory=d)
    finally:
        c.close()
    assert path.read_bytes() == before


# ── migrate: a split that cannot cut two statements on one line ──

@pytest.mark.xfail(strict=True, reason=(
    "migrate.py:45-49 statements() cuts a script per line, so 'CREATE TABLE b; CREATE TABLE c;' "
    "on one line comes back as one chunk that conn.execute refuses; the docstring promises the "
    "split is decided by sqlite3"))
def test_two_statements_on_one_line_are_split_and_both_run(tmp_path):
    assert migrate.statements('CREATE TABLE b (y); CREATE TABLE c (z);\n') == [
        'CREATE TABLE b (y);', 'CREATE TABLE c (z);']
    d = _dir(tmp_path, 'm', {'0001_init.sql': 'CREATE TABLE a (x);\n'
                                             'CREATE TABLE b (y); CREATE TABLE c (z);\n'})
    c = connection.connect(str(tmp_path / 'one-line.db'))
    try:
        assert migrate.migrate(c, directory=d) == 1
        assert {'a', 'b', 'c'} <= _tables(c)
    finally:
        c.close()


# ── connection: a reader must not create the file it reads ──

@pytest.mark.xfail(strict=True, reason=(
    "connection.py:69 connect(readonly=True) on a missing path makes an empty archeus.db, since "
    "sqlite3.connect creates the file; inspect() refuses it (connection.py:91, pinned by "
    "test_inspect_refuses_a_missing_file_and_creates_nothing)"))
def test_a_reader_does_not_create_a_missing_database(tmp_path):
    path = tmp_path / 'absent.db'
    connection.connect(str(path), readonly=True).close()
    assert not path.exists()


@pytest.mark.xfail(strict=True, reason=(
    "connection.py:74 the PRAGMA synchronous read raises on a non-SQLite file before the close "
    "at :80 that the refusal branch uses, so the open connection and its file handle leak"))
def test_a_failed_open_closes_the_connection_it_made(tmp_path, monkeypatch):
    path = tmp_path / 'garbage.db'
    path.write_bytes(b'x' * 4096)
    made = []
    real_connect = sqlite3.connect

    def spy(*args, **kwargs):
        conn = real_connect(*args, **kwargs)
        made.append(conn)
        return conn

    monkeypatch.setattr(connection.sqlite3, 'connect', spy)
    with pytest.raises(sqlite3.DatabaseError):
        connection.connect(str(path))
    with pytest.raises(sqlite3.ProgrammingError):
        made[0].execute('SELECT 1')


# ── rows: a JSON body round-trips whole and a bad one fails loudly ──

def test_a_body_with_nul_surrogate_and_two_megabytes_round_trips(tmp_path):
    title = 'a\x00b\ud800' + 'z' * BIG
    e = _mission(title=title)
    _, body = rows.encode(e, ())
    got = rows.decode(entities.Mission, _record(tmp_path / 'big.db', body, e.id))
    assert got.entity.title == title
    assert got.entity.id == e.id


class _Unserialisable:
    def to_dict(self):
        return {'id': 'u1', 'tag': {1, 2}}


def test_a_value_json_cannot_carry_is_refused_by_encode():
    with pytest.raises(TypeError):
        rows.encode(_Unserialisable(), ())


def test_a_null_body_fails_instead_of_decoding_to_defaults(tmp_path):
    with pytest.raises(TypeError):
        rows.decode(entities.Mission, _record(tmp_path / 'null.db', None))


@pytest.mark.parametrize('body', ['null', '[1]'], ids=['null', 'list'])
def test_a_body_that_is_json_but_not_an_object_fails_loudly(tmp_path, body):
    with pytest.raises((AttributeError, TypeError)):
        rows.decode(entities.Mission, _record(tmp_path / 'shape.db', body))


# ── rows: a non-finite number is not strict JSON ──

class _Carrier:
    def to_dict(self):
        return {'id': 'c1', 'weight': float('nan'), 'ceiling': float('inf')}


@pytest.mark.xfail(strict=True, reason=(
    "rows.py:93 json.dumps(data, sort_keys=True) lets NaN and Infinity through as non-JSON "
    "tokens into the body column; writer.py:234 and writer.py:476 do the same for event payloads "
    "and stored responses"))
def test_a_non_finite_number_is_refused_before_it_reaches_the_json_column():
    with pytest.raises(ValueError):
        rows.encode(_Carrier(), ())


# ── bm25: characters the tokeniser does not read, and length ──

def test_a_nul_inside_a_document_is_a_separator_not_a_match():
    res = bm25.normalised('alpha', {'a': 'alpha\x00beta', 'b': 'gamma'})
    assert res['a'] == (1.0, ['alpha'])
    assert res['b'] == (0.0, [])


def test_a_lone_surrogate_in_a_document_still_scores_its_words():
    res = bm25.normalised('alpha', {'a': 'alpha\ud800', 'b': 'beta'})
    assert res['a'] == (1.0, ['alpha'])


def test_a_very_long_document_ranks_below_a_short_one_and_stays_in_range():
    res = bm25.normalised('alpha', {'short': 'alpha', 'long': 'alpha ' + 'filler ' * 200_000})
    assert res['short'][0] == 1.0
    assert 0.0 <= res['long'][0] < 1.0


def test_keys_are_opaque_and_come_back_unchanged():
    res = bm25.normalised('alpha', {7: 'alpha', (1, 2): 'beta'})
    assert res[7] == (1.0, ['alpha'])
    assert (1, 2) in res
