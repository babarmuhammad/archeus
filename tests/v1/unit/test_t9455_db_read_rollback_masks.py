"""PROPOSED-455-2 (card T-3335): Database.read()'s `finally: conn.execute('ROLLBACK')`
at archeus/infra/db/__init__.py:58-80 (the line carrying the defect is
`conn.execute('ROLLBACK')        # read-only: ending the snapshot` at :73-74,
with `clean = True` at :76 sitting after it).

A failing ROLLBACK in that finally-clause replaces the caller's real error,
and a failing ROLLBACK after a successful query raises at all — while the
connection is already on its way to conn.close(). These probes open no
sqlite connection at all: read() touches only self._closed, self._idle,
conn.execute and conn.close, so a FakeConn pre-filled into db._idle keeps
connection.connect unreached (except probe 3, which monkeypatches it).
"""

import sqlite3

import pytest

from archeus.infra.db import Database


class FakeConn:
    """Stands in for a read connection: records every sql string, and raises
    the configured error for the configured verb."""

    def __init__(self, rollback_error=None, begin_error=None):
        self.sql = []
        self.closed = False
        self._rollback_error = rollback_error
        self._begin_error = begin_error

    def execute(self, sql):
        verb = sql.split()[0].upper()
        self.sql.append(sql)
        if verb == 'ROLLBACK' and self._rollback_error is not None:
            raise self._rollback_error
        if verb == 'BEGIN' and self._begin_error is not None:
            raise self._begin_error

    def close(self):
        self.closed = True


ROLLBACK_FAIL = sqlite3.OperationalError(
    'cannot rollback - no transaction is active')


def _db():
    return Database('unused.db', writer=None)


def test_a_failing_rollback_does_not_replace_the_callers_error():
    """The DEFECT probe: the body's RuntimeError must survive a ROLLBACK that
    fails; the connection is discarded either way, so the rollback error is
    worth nothing here."""
    db = _db()
    conn = FakeConn(rollback_error=ROLLBACK_FAIL)
    db._idle.put(conn)

    with pytest.raises(RuntimeError, match='the query broke'):
        with db.read() as c:
            raise RuntimeError('the query broke')

    assert conn.sql == ['BEGIN', 'ROLLBACK']
    assert conn.closed is True
    assert db._idle.qsize() == 0


@pytest.mark.xfail(strict=True, reason='OWNER: test_r52_t2220_a_failed_rollback_does_not_pool_the_connection '
                   'pins that a failed ROLLBACK after a clean read raises; decide whether it should')
def test_a_failing_rollback_after_a_successful_query_raises_nothing():
    """The second harm: a query that completed normally must not be reported
    as a failure because ending its snapshot failed."""
    db = _db()
    conn = FakeConn(rollback_error=ROLLBACK_FAIL)
    db._idle.put(conn)

    with db.read() as c:
        rows = list(c.sql)

    assert rows == ['BEGIN']
    assert conn.closed is True
    assert db._idle.qsize() == 0


@pytest.mark.xfail(strict=True, reason='OWNER: same pin as the probe above; the first half of this '
                   'probe needs a clean read whose failed ROLLBACK raises nothing')
def test_a_connection_whose_rollback_failed_is_never_lent_again(monkeypatch):
    """The safety half of the fix: a connection whose ROLLBACK failed can
    still be inside a transaction, so it must never return to the pool. This
    stops an over-simplification that swallows the rollback error *and*
    pools the connection."""
    db = _db()
    conn = FakeConn(rollback_error=ROLLBACK_FAIL)
    db._idle.put(conn)

    with db.read() as c:
        list(c.sql)

    assert db._idle.qsize() == 0            # discarded, not pooled

    fresh = FakeConn()
    monkeypatch.setattr('archeus.infra.db.connection.connect',
                        lambda path, readonly=False: fresh)
    with db.read() as c:
        assert c is fresh

    assert conn.sql.count('BEGIN') == 1      # the second BEGIN is not on conn
    assert fresh.sql == ['BEGIN', 'ROLLBACK']
    assert db._idle.qsize() == 1
    assert db._idle.get_nowait() is fresh


def test_a_clean_read_is_still_lent_back_to_the_pool():
    """GREEN control, before and after: the reader-pool behaviour the file
    exists for must not regress."""
    db = _db()
    conn = FakeConn()
    db._idle.put(conn)

    with db.read():
        pass

    assert conn.sql == ['BEGIN', 'ROLLBACK']
    assert conn.closed is False
    assert db._idle.get_nowait() is conn


def test_a_query_error_with_a_working_rollback_still_propagates_and_pools():
    """GREEN control, before and after: a body error propagates; when the
    rollback itself works the snapshot is ended, so the connection is pooled
    again (base behaviour, kept by the fix)."""
    db = _db()
    conn = FakeConn()
    db._idle.put(conn)

    with pytest.raises(KeyError):
        with db.read():
            raise KeyError('no such table')

    assert conn.closed is False
    assert db._idle.get_nowait() is conn


def test_a_closed_database_is_refused_before_any_connection_is_taken():
    """GREEN control, before and after: the closed check at :61-62 runs
    before the pool is touched, and leaves the pooled connection alone."""
    db = _db()
    conn = FakeConn()
    db._idle.put(conn)
    db._closed = True

    with pytest.raises(RuntimeError, match='the database is closed'):
        with db.read():
            pass

    assert conn.closed is False
    assert db._idle.qsize() == 1
