"""Card T-3404 (P24): the discard-close in Database.read()'s outer `finally`
(archeus/infra/db/__init__.py, `if self._closed or not clean: conn.close()`)
is unguarded. When the body raised AND the ROLLBACK also failed, the
connection is discarded, and a close() error raised there replaces the
body's exception: the caller sees the close error and the real cause is
demoted to __context__. The drain loop in Database.close() already suppresses
close errors for exactly this reason; the discard path must too.

The trigger below is the card's: a body error + a ROLLBACK that fails + a
close() that fails. The test opens a real Database on a tmp ARCHEUS_HOME and
monkeypatches archeus.infra.db.connection.connect so the READ connection
raises on execute('ROLLBACK') and on close(). The write connection stays
genuine: migrations and the writer thread must work for the Database to open
at all, and neither is part of the defect.

Before the fix the propagated error is ConnectionError (the close error) and
this test is red; after wrapping the discard-close in
contextlib.suppress(Exception) the body's ValueError('body') propagates.
Removing the suppress makes it fail again.
"""

import sqlite3

import pytest

from archeus.infra.db import Database
from archeus.infra.db import connection as connection_module

_real_connect = connection_module.connect


class _RollbackAndCloseFail:
    """A read connection whose ROLLBACK and close() both raise. Everything
    else (BEGIN, the body's queries) goes to the real connection; close()
    does close the real connection before raising, so no fd leaks."""

    def __init__(self, conn):
        self._conn = conn
        self.close_attempts = 0

    def execute(self, sql, *args, **kwargs):
        if sql.split()[0].upper() == 'ROLLBACK':
            raise sqlite3.OperationalError('cannot ROLLBACK: simulated fault')
        return self._conn.execute(sql, *args, **kwargs)

    def close(self):
        self.close_attempts += 1
        try:
            self._conn.close()
        finally:
            raise ConnectionError('close failed: simulated fault')


def test_body_error_survives_a_failing_rollback_and_a_failing_close(archeus_home, monkeypatch):
    """The DEFECT probe: with a body error in flight, the failed ROLLBACK is
    already discarded-without-raising (a body error outranks it), so the
    discard-close must not be able to speak either: ValueError('body') is
    what the caller must see."""
    made = []

    def fake_connect(path, *, readonly=False):
        conn = _real_connect(path, readonly=readonly)
        if readonly:
            conn = _RollbackAndCloseFail(conn)
            made.append(conn)
        return conn

    monkeypatch.setattr('archeus.infra.db.connection.connect', fake_connect)

    db = Database.open()
    try:
        with pytest.raises(ValueError, match='body'):
            with db.read():
                raise ValueError('body')

        # the connection really was the failing one, it really was discarded
        # (close attempted, nothing pooled), and the caller still got the body error
        assert len(made) == 1
        assert made[0].close_attempts == 1
        assert db._idle.qsize() == 0
    finally:
        db.close()
