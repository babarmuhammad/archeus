"""T-1908: edge probes for archeus/infra/eventlog (outbox, consumers, retention) and
archeus/infra/db/backup.py. Probes that pass pin correct edges; a probe that fails on a
real source defect is a strict xfail naming the file:line. Existing coverage is cited
in the test that depends on it and not repeated: backup overwrite and replace=False
refusal (test_gaps_infra_db_backup.py, test_gaps13_infra_db_backup_a.py), keep below one,
negative retention window, a consumer parked at cursor 0, a handler failing mid-batch,
and a cursor moving backwards (test_gaps_infra_eventlog_*.py).

Everything is SQLite under the test's own ARCHEUS_HOME or tmp_path. No process, socket,
clock read or sleep: instants are literals and the OS seams are monkeypatched.
"""

import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone

import pytest

from archeus.core.domain import ids
from archeus.core.domain.events import REGISTRY, Event
from archeus.core.domain.values import Ref
from archeus.infra.db import Database, backup
from archeus.infra.eventlog import consumers, outbox, retention

FUTURE = '2099-01-01T00:00:00.000Z'
OLD = '2001-01-01T00:00:00.000Z'


@pytest.fixture
def db(archeus_home):
    d = Database.open()
    yield d
    d.close()


@pytest.fixture
def actor():
    return Ref('user_device', ids.new_id('principal'))


@pytest.fixture
def new_mission(db, actor):
    from archeus.core.application import commands

    def make():
        return db.writer.execute(commands.create_mission,
                                 {'actor': actor, 'title': 'M', 'objective': 'o'})
    return make


def _event(actor, payload):
    etype = 'mission.created'
    kind = REGISTRY[etype][1]
    return Event(id=ids.new_ulid(), type=etype, at=OLD, actor=actor,
                 subject=Ref(kind, ids.new_id(kind)), payload=payload)


def _append(tx, *, event):
    return tx.append(event)


def _seqs(db):
    with db.read() as r:
        return [x[0] for x in r.execute('SELECT seq FROM events ORDER BY seq')]


def _head(db):
    with db.read() as r:
        return outbox.head(r)


def _cursor(db, name):
    with db.read() as r:
        return consumers.cursor(r, name)


def _prune(db, **kw):
    return db.writer.execute(retention.prune, kw)


def _set_cursor(tx, *, name, last_seq):
    tx.execute('INSERT INTO consumer_cursors (name, last_seq, updated_at) VALUES (?, ?, ?)',
               (name, last_seq, OLD))


# ── outbox: payloads ──────────────────────────────────────────────────────────────


@pytest.mark.parametrize('bad', [{'when': object()}, {'tags': {1, 2}}, {'n': float('nan')},
                                 {'n': float('inf')}, {'n': float('-inf')}],
                         ids=['object', 'set', 'nan', 'inf', '-inf'])
def test_a_payload_that_is_not_strict_json_is_refused_before_any_row(db, actor, bad):
    """events.py:246 — Event.__post_init__ encodes with allow_nan=False, so a NaN or an
    infinity never reaches writer.append, and nothing is stored."""
    with pytest.raises(ValueError):
        _event(actor, bad)
    assert _seqs(db) == []


def test_a_large_payload_is_stored_and_replayed_intact(db, actor, new_mission):
    text = 'x' * 200_000
    db.writer.execute(_append, {'event': _event(actor, {'blob': text, 'n': 1})})
    with db.read() as r:
        (got,) = outbox.events_after(r, 0, limit=10)
    assert got.payload == {'blob': text, 'n': 1}


# ── consumers: cursor offsets ─────────────────────────────────────────────────────


def test_a_negative_cursor_row_is_refused_by_the_schema(db):
    with pytest.raises(sqlite3.IntegrityError):
        db.writer.execute(_set_cursor, {'name': 'c', 'last_seq': -1})


def test_a_non_integer_cursor_stops_the_consumer_before_any_handler_runs(db, new_mission):
    new_mission()
    db.writer.execute(_set_cursor, {'name': 'c', 'last_seq': 'abc'})
    calls = []
    with pytest.raises(ValueError):
        consumers.deliver(db, 'c', lambda e: calls.append(e) or 'ok')
    assert calls == []
    assert _cursor(db, 'c') == 'abc'


def test_a_cursor_beyond_the_end_fails_closed_and_runs_no_handler(db, new_mission):
    new_mission()
    db.writer.execute(_set_cursor, {'name': 'c', 'last_seq': _head(db) + 5})
    calls = []
    with pytest.raises(outbox.CursorExpired) as info:
        consumers.deliver(db, 'c', lambda e: calls.append(e) or 'ok')
    assert info.value.reason == 'ahead'
    assert calls == []


# ── retention: cutoffs ────────────────────────────────────────────────────────────


def test_a_zero_day_window_at_a_future_instant_expires_the_whole_log(db, new_mission):
    new_mission()
    new_mission()
    db.writer.execute(_set_cursor, {'name': 'c', 'last_seq': _head(db)})
    result = _prune(db, now=FUTURE, keep_days=0)
    assert result['events'] == 2
    assert _seqs(db) == []
    with db.read() as r:
        assert outbox.floor(r) == _head(db)
        with pytest.raises(outbox.CursorExpired):
            outbox.events_after(r, 0)


def test_a_nan_window_is_refused_and_removes_nothing(db, new_mission):
    new_mission()
    before = _seqs(db)
    with pytest.raises(ValueError):
        _prune(db, now=FUTURE, keep_days=float('nan'))
    assert _seqs(db) == before


@pytest.mark.xfail(strict=True, reason="retention.py:27 timedelta/iso overflow for a window of "
                   "about 2000 years aborts prune instead of keeping the log")
def test_a_window_too_large_to_date_keeps_the_log(db, new_mission):
    """retention.py:27 — `now - timedelta(days=keep_days)` overflows for a window of
    about 2000 years and up, and the command aborts. A window that long has nothing
    outside it, so the log should be kept, not the whole maintenance run failed."""
    new_mission()
    before = _seqs(db)
    result = _prune(db, now=FUTURE, keep_days=10 ** 6)
    assert result['events'] == 0
    assert _seqs(db) == before


@pytest.mark.xfail(strict=True, reason="retention.py:30 the clamp reads only consumer_cursors "
                   "rows, so a consumer that never ran (no row) does not hold its unread events")
def test_a_consumer_that_never_ran_still_holds_its_unread_events(db, new_mission):
    """retention.py:30 — the clamp reads only consumer_cursors rows. A worker that has
    never delivered has no row, consumers.cursor reads it as 0, and the events it has
    not read are pruned anyway. The module's own contract says a registered consumer's
    unread events are never removed."""
    new_mission()
    new_mission()
    db.writer.execute(consumers._advance, {'name': 'reader', 'seq': _head(db)})
    assert _cursor(db, 'never-ran') == 0
    before = _seqs(db)
    _prune(db, now=FUTURE, keep_days=0)
    assert _seqs(db) == before


# ── backup: targets ───────────────────────────────────────────────────────────────


@pytest.fixture
def live(tmp_path):
    path = str(tmp_path / 'live' / 'archeus.db')
    os.makedirs(os.path.dirname(path))
    con = sqlite3.connect(path)
    con.execute('CREATE TABLE t (x)')
    con.execute('INSERT INTO t VALUES (1)')
    con.commit()
    yield con, path
    con.close()


def _rows(path):
    with closing(sqlite3.connect(path)) as con:
        return con.execute('SELECT count(*) FROM t').fetchone()[0]


def test_a_directory_at_the_target_is_refused_and_left_as_it_is(live, tmp_path):
    con, _ = live
    dest = tmp_path / 'bk' / 'snap.db'
    dest.mkdir(parents=True)
    with pytest.raises(OSError):
        backup.backup(con, str(dest))
    assert dest.is_dir()


@pytest.mark.xfail(strict=True, reason="backup.py:50-56 os.replace onto a directory fails and the "
                   "finally at :53 only closes the target, so the full scratch copy is left behind")
def test_a_failed_copy_into_a_directory_leaves_no_scratch_file(live, tmp_path):
    """backup.py:50-56 — the copy lands in `dest + '.tmp'`, and `os.replace` onto the
    directory fails. The `finally` only closes the target: the full scratch snapshot is
    left in the folder until some later backup happens to clear it."""
    con, _ = live
    dest = tmp_path / 'bk' / 'snap.db'
    dest.mkdir(parents=True)
    with pytest.raises(OSError):
        backup.backup(con, str(dest))
    assert not os.path.exists(str(dest) + '.tmp')


@pytest.mark.xfail(strict=True, reason="backup.py:50-53 the failure path has no scratch cleanup, so "
                   "empty scratch sqlite3.connect created stays on disk after a failed snapshot")
def test_a_failed_snapshot_leaves_no_scratch_file(live, tmp_path):
    """backup.py:50-53 — `source.backup` raises, the except path has no cleanup, and the
    empty scratch `sqlite3.connect` created stays on disk. The module docstring promises
    a backup name is never left truncated; the scratch name is not covered by that
    promise, so this is a leftover, not a torn backup."""

    class Dead:
        def backup(self, target):
            raise sqlite3.OperationalError('disk I/O error')

    dest = str(tmp_path / 'bk' / 'daily.db')
    os.makedirs(os.path.dirname(dest))
    with pytest.raises(sqlite3.OperationalError):
        backup.backup(Dead(), dest)
    assert not os.path.exists(dest)
    assert not os.path.exists(dest + '.tmp')


@pytest.mark.xfail(strict=True, reason="backup.py:56 nothing stops dest being the open source "
                   "file, so os.replace swaps the live database under its own connection")
def test_a_backup_onto_the_source_database_is_refused(tmp_path):
    """backup.py:56 — the module promises the source is never written to, but
    `os.replace(tmp, dest)` with dest equal to the open source file replaces the live
    database under its own connection. It must be refused with ValueError."""
    path = str(tmp_path / 'live.db')
    con = sqlite3.connect(path)
    con.execute('CREATE TABLE t (x)')
    con.execute('INSERT INTO t VALUES (1)')
    con.commit()
    try:
        with pytest.raises(ValueError):
            backup.backup(con, path)
    finally:
        con.close()
    assert _rows(path) == 1


def test_a_missing_drive_fails_before_anything_is_created(live, tmp_path, monkeypatch):
    con, _ = live
    folder = str(tmp_path / 'Z-missing' / 'bk')

    def gone(path, *a, **kw):
        raise FileNotFoundError(2, 'The system cannot find the path specified', path)

    monkeypatch.setattr(backup.os, 'makedirs', gone)
    with pytest.raises(FileNotFoundError):
        backup.backup(con, os.path.join(folder, 'snap.db'))
    assert not os.path.exists(os.path.join(folder, 'snap.db.tmp'))


def test_a_backup_inside_the_database_folder_leaves_the_live_database_alone(live):
    con, path = live
    folder = os.path.dirname(path)
    backup.backup(con, os.path.join(folder, 'copy.db'))
    assert _rows(os.path.join(folder, 'copy.db')) == 1
    assert _rows(path) == 1


def test_a_backup_taken_while_another_connection_is_writing_holds_only_committed_rows(tmp_path):
    path = str(tmp_path / 'busy.db')
    src = sqlite3.connect(path, isolation_level=None)
    src.execute('PRAGMA journal_mode=WAL')
    src.execute('CREATE TABLE t (x)')
    src.execute('INSERT INTO t VALUES (1)')
    src.execute('INSERT INTO t VALUES (2)')
    writer = sqlite3.connect(path, isolation_level=None)
    writer.execute('BEGIN IMMEDIATE')
    writer.execute('INSERT INTO t VALUES (99)')
    try:
        dest = backup.backup(src, str(tmp_path / 'snap.db'))
        writer.execute('ROLLBACK')
    finally:
        writer.close()
        src.close()
    assert _rows(dest) == 2
    with closing(sqlite3.connect(dest)) as con:
        assert con.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
