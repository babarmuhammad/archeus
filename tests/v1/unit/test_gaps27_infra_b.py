"""Round-2 infra probes (T-2003): migrate versions, rows codec depth, retention input types,
task_worktree key type, and artifact tmp-name collisions.

Covered elsewhere and not repeated here: writer and connection pragmas, corrupt-file
refusal, discovery lock and core.json shape, path device names and legacy home, the
eventlog cursor contract, NaN windows and prune prefix maths (see the gaps27 files and
the gaps_infra_* files).
"""

import os
import sqlite3
from datetime import datetime, timezone

import pytest

from archeus.core.domain import entities
from archeus.infra import paths
from archeus.infra.artifacts import store
from archeus.infra.db import Database, connection, migrate, rows
from archeus.infra.eventlog import retention

NOW = '2026-06-01T00:00:00Z'


@pytest.fixture
def db(tmp_path):
    database = Database.open(str(tmp_path / 'archeus.db'))
    yield database
    database.close()


# ── migrate: a version that is not a schema number ──

@pytest.mark.xfail(strict=True, reason="migrate.py:72 `have > 0` reads a negative user_version "
                   "as unversioned: no pre-migration backup, and the migrations run on it "
                   "(migrate.py:68 refuses only versions above latest)")
def test_a_negative_user_version_is_refused_and_no_migration_runs(tmp_path):
    path = str(tmp_path / 'neg.db')
    raw = sqlite3.connect(path)
    raw.execute('PRAGMA user_version = -1')
    raw.close()
    conn = connection.connect(path)
    try:
        with pytest.raises(migrate.MigrationError):
            migrate.migrate(conn)
        assert migrate.version(conn) == -1
        assert conn.execute("SELECT count(*) FROM sqlite_master WHERE type = 'table'").fetchone()[0] == 0
    finally:
        conn.close()


# ── rows: a stored body nested past the parser's depth ──

@pytest.mark.xfail(strict=True, reason="rows.py:98 json.loads lets RecursionError escape a "
                   "deeply nested body; discovery.py refuses the same input as unreadable")
def test_a_body_nested_past_the_parser_depth_is_refused_as_a_value_error():
    depth = 100_000
    record = {'body': '[' * depth + ']' * depth, 'version': 1, 'created_at': 'x',
              'updated_at': 'x', 'created_by': 'x', 'updated_by': 'x'}
    with pytest.raises(ValueError):
        rows.decode(entities.Mission, record)


# ── retention: input types that are not a window ──

@pytest.mark.xfail(strict=True, reason="retention.py:24 `keep_days < 0` accepts True as 1 day; "
                   "outbox.py:58-60 refuses bool for its integer inputs")
def test_a_boolean_window_is_refused_as_the_other_numeric_inputs_are(db):
    with pytest.raises((TypeError, ValueError)):
        db.writer.execute(retention.prune, {'now': NOW, 'keep_days': True})


@pytest.mark.xfail(strict=True, reason="retention.py:21 `now.replace` on a non-string leaks "
                   "AttributeError instead of a clean TypeError/ValueError")
def test_a_non_datetime_now_is_refused_with_a_type_or_value_error(db):
    with pytest.raises((TypeError, ValueError)):
        db.writer.execute(retention.prune, {'now': 1780272000, 'keep_days': 180})


# ── paths: a task key that is not a string ──

@pytest.mark.xfail(strict=True, reason="paths.py:109 `key.casefold()` raises AttributeError on a "
                   "non-string key; verify_key_parts (test_gaps18/test_pins) refuses the same with ValueError")
def test_a_task_key_that_is_not_a_string_is_a_value_error_like_a_verifier_key():
    with pytest.raises(ValueError):
        paths.task_worktree('project_00000000000000000000000000',
                            'mission_00000000000000000000000000', None)


# ── artifacts: two writers of the same bytes in one process ──

class _InterleavedOs:
    """Delegates to os; runs `hook` inside the first fsync, as a second writer of the
    same bytes would, before the first writer reaches its rename."""

    def __init__(self, hook):
        self._hook = hook
        self._fired = False

    def __getattr__(self, name):
        return getattr(os, name)

    def fsync(self, fd):
        if not self._fired:
            self._fired = True
            self._hook()
        return os.fsync(fd)


@pytest.mark.xfail(strict=True, reason="store.py:36 the tmp name is '<dest>.<pid>.tmp', the same "
                   "for every thread of one process; the second put's os.replace (store.py:41) "
                   "then fails on the first writer's file")
def test_two_writers_of_the_same_bytes_in_one_process_both_succeed(tmp_path, monkeypatch):
    data = b'the same bytes from two writers'
    home = str(tmp_path / 'home')
    seen = []

    def second_writer():
        seen.append(store.put(data, home))

    monkeypatch.setattr(store, 'os', _InterleavedOs(second_writer))
    sha = store.put(data, home)
    assert seen == [sha]
    assert store.get(sha, home) == data


# ── database: a read after close is a clean refusal ──

def test_a_read_after_close_is_refused_with_a_runtime_error(tmp_path):
    database = Database.open(str(tmp_path / 'closed.db'))
    database.close()
    with pytest.raises(RuntimeError):
        with database.read():
            pass
