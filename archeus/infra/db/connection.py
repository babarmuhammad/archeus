"""Opening a connection: the version gate and the pragmas, in one place.

Every connection to archeus.db is made by `connect()`, so every one gets the
same settings. Each non-default setting is architectural, not taste:

journal_mode=WAL   readers never block the writer and the writer never blocks
                   readers (ADR-0002); persistent in the file, set by the writer.
synchronous=FULL   a command is acknowledged only after COMMIT, and FULL makes
                   that commit survive power loss, not just a process crash
                   (NORMAL in WAL may roll back the last commits on power loss).
                   Measured on the dev box: ~2000 commits/s, against the plan's
                   500 commands/s floor.
foreign_keys=ON    off by default in SQLite and per connection, so it is set on
                   every one.
busy_timeout=5000  readers can still meet SQLITE_BUSY in WAL (recovery after an
                   unclean exit, a checkpoint restart); waiting briefly beats
                   failing a query.
query_only=ON      on every read connection: only the writer thread writes.
isolation_level=None
                   the sqlite3 module's implicit BEGIN is disabled; the writer
                   issues `BEGIN IMMEDIATE`/`COMMIT` itself, so what is one
                   transaction is decided in one visible place.

SQLite older than 3.31 is refused, and the schema uses nothing newer
(no RETURNING, no STRICT, no JSON functions — json1 is not in every 3.31 build).
"""

import os
import pathlib
import sqlite3

from .. import paths

MIN_SQLITE = (3, 31, 0)
DB_NAME = 'archeus.db'
BUSY_TIMEOUT_MS = 5000


class SQLiteTooOld(RuntimeError):
    pass


class Connection(sqlite3.Connection):
    """`homes_cache`: the one dict of the Database that opened this connection
    (resources.homes keeps what it derived from the RouteDecision history there);
    None for a connection nothing owns."""
    homes_cache = None


def require_sqlite(version=None):
    """Refuse a SQLite build older than MIN_SQLITE (plan §31.1 P2)."""
    got = tuple(sqlite3.sqlite_version_info if version is None else version)
    if got < MIN_SQLITE:
        raise SQLiteTooOld('Archeus needs SQLite %s or newer; this Python has %s'
                           % ('.'.join(map(str, MIN_SQLITE)), '.'.join(map(str, got))))


def db_path(home=None):
    """`<ARCHEUS_HOME>/archeus.db` — resolved at call time, like every V1 path."""
    return os.path.join(paths.archeus_home() if home is None else os.path.abspath(home),
                        DB_NAME)


def read_only_uri(path):
    """The SQLite URI that opens *path* read-only, for every read-only opener."""
    uri = pathlib.Path(path).absolute().as_uri()
    if not uri.startswith('file:///'):      # UNC: SQLite refuses file://server as an authority
        uri = 'file:////' + uri[len('file://'):]
    return uri + '?mode=ro'


def connect(path, *, readonly=False):
    """A connection with the architectural pragmas. Read connections are
    `query_only` and may be shared across threads by the pool that owns them
    (one thread at a time); the write connection belongs to the writer thread."""
    require_sqlite()
    target = read_only_uri(path) if readonly else path
    conn = sqlite3.connect(target, uri=readonly, isolation_level=None,
                           check_same_thread=not readonly, timeout=BUSY_TIMEOUT_MS / 1000,
                           factory=Connection)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA busy_timeout = %d' % BUSY_TIMEOUT_MS)
        conn.execute('PRAGMA foreign_keys = ON')
        conn.execute('PRAGMA synchronous = FULL')
        if readonly:
            conn.execute('PRAGMA query_only = ON')
        else:
            mode = conn.execute('PRAGMA journal_mode = WAL').fetchone()[0]
            if mode.lower() != 'wal':
                raise RuntimeError('SQLite refused WAL mode for %s (got %r)' % (path, mode))
    except BaseException:
        conn.close()
        raise
    return conn


def hold(path):
    """A connection holding the exclusive lock of the file at *path*, made if absent: the
    system drops the lock when the process dies. Never blocks: raises if it is held."""
    conn = sqlite3.connect(path, timeout=0, isolation_level=None)
    try:
        conn.execute('BEGIN EXCLUSIVE')
    except BaseException:
        conn.close()
        raise
    return conn


def inspect(path):
    """A connection that cannot write the FILE at all (`mode=ro`), not only its
    rows: `archeus doctor`'s. A query_only connection still checkpoints a WAL
    when it is the last to close, which would rewrite a database Core crashed
    out of; this one leaves recovery to Core."""
    require_sqlite()
    conn = sqlite3.connect(read_only_uri(path), uri=True,
                           isolation_level=None, timeout=BUSY_TIMEOUT_MS / 1000)
    try:
        conn.execute('PRAGMA query_only = ON')
    except BaseException:
        conn.close()
        raise
    return conn
