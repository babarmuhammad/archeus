"""`archeus doctor` (P21 slice D, p21-design-gate D8, plan section 28).

It lives on Core's side of L1 (test_api_structure): the CLI only dispatches
here. It reads, and nothing else - it has to work with Core down, which is when
a doctor is wanted, so it opens the database itself, read-only at the file.
"""

import datetime as dt
import json
import os
import sqlite3

from ..infra.db import connection, migrate
from . import redact
from .domain import states
from .execution import manager

#: exit codes, one bit per kind of finding (P21 D8)
DOCTOR_DB, DOCTOR_SCHEMA, DOCTOR_LAG, DOCTOR_STUCK, DOCTOR_HOOK = 1, 2, 4, 8, 16
DOCTOR_UNREADABLE = 32          # a RUNNING execution whose body cannot be read (fyq1599, Q328)
LAG_WARN = 1000                 # events a consumer may trail by before it is a finding
STUCK_S = 6 * 3600              # an unfinished execution untouched this long is stuck


def _plain(text):
    return ''.join(c if c.isprintable() else '?' for c in text)


def doctor(now=None):
    """Read-only checks (plan section 28, p21-design-gate D8). It opens the
    database with `connection.inspect` (the file cannot be written; SQLite may
    leave its empty -wal/-shm sidecars beside it), never starts Core, never reads
    a credential and prints only ids, counts and paths."""
    if now is not None and now.tzinfo is None:
        raise ValueError('doctor needs an aware now, not %r' % (now,))
    code = 0

    def finding(bit, msg):
        nonlocal code
        code |= bit
        print('FINDING ' + _plain(msg))

    path = connection.db_path()
    if not os.path.isfile(path):
        finding(DOCTOR_DB, 'no database at %s (Core has never run here)' % path)
    else:
        conn = None
        try:
            conn = connection.inspect(path)
            check = [r[0] for r in conn.execute('PRAGMA integrity_check')]
            if check == ['ok']:
                print('database: integrity ok (%s)' % _plain(path))
            else:
                finding(DOCTOR_DB, 'database integrity: %s' % '; '.join(check[:5]))
            have, latest = migrate.version(conn), migrate.migrations()[-1][0]
            if have != latest:
                finding(DOCTOR_SCHEMA, 'schema %d, this Archeus expects %d%s' % (
                    have, latest, ' (Core migrates it when it starts)' if have < latest else ''))
            try:
                head = conn.execute('SELECT COALESCE(MAX(seq), 0) FROM events').fetchone()[0]
                for name, last in conn.execute('SELECT name, last_seq FROM consumer_cursors '
                                               'ORDER BY name'):
                    if head - last > LAG_WARN:
                        finding(DOCTOR_LAG, 'consumer %s is %d events behind' % (name, head - last))
                print('consumers: checked against event %d' % head)
            except sqlite3.OperationalError as e:      # a missing table is the schema; a lock is not
                finding(DOCTOR_SCHEMA if 'no such' in str(e) else DOCTOR_DB,
                        'consumers not checked: %s' % redact.redact(str(e)))
            now = now or dt.datetime.now(dt.timezone.utc)
            cutoff = (now.astimezone(dt.timezone.utc) - dt.timedelta(seconds=STUCK_S)).isoformat(
                timespec='milliseconds').replace('+00:00', 'Z')
            ended = tuple(states.terminal('execution'))
            guard = 'state NOT IN (%s) AND ' % ','.join('?' * len(ended)) if ended else ''
            try:
                for xid, state, at in conn.execute(
                        'SELECT id, state, updated_at FROM executions WHERE %supdated_at < ? '
                        'ORDER BY updated_at' % guard, ended + (cutoff,)):
                    finding(DOCTOR_STUCK, 'execution %s %s since %s' % (xid, state, at))
            except sqlite3.OperationalError as e:
                finding(DOCTOR_SCHEMA if 'no such' in str(e) else DOCTOR_DB,
                        'executions not checked: %s' % redact.redact(str(e)))
            try:
                for xid, raw in conn.execute(
                        "SELECT id, body FROM executions WHERE state = 'RUNNING'"):
                    try:
                        body = json.loads(raw)
                    except (ValueError, TypeError, RecursionError):
                        body = None
                    if not isinstance(body, dict):
                        finding(DOCTOR_UNREADABLE, 'execution %s RUNNING: body unreadable, '
                                'it still holds its concurrency slot' % xid)
            except sqlite3.OperationalError as e:
                finding(DOCTOR_SCHEMA if 'no such' in str(e) else DOCTOR_DB,
                        'running executions not checked: %s' % redact.redact(str(e)))
        # a malformed or torn file, or one the connection cannot open: the case doctor is for
        except (sqlite3.DatabaseError, OSError, ValueError) as e:
            finding(DOCTOR_DB, 'database %s cannot be read: %s' % (path, redact.redact(str(e))))
        finally:
            if conn is not None:
                conn.close()
    try:
        with open(manager.HOOK, encoding='utf-8-sig') as f:
            compile(f.read(), manager.HOOK, 'exec')
        print('hook: %s' % _plain(manager.HOOK))
    except (OSError, ValueError, SyntaxError) as e:
        finding(DOCTOR_HOOK, 'the execution hook %s: %s' % (manager.HOOK, e))
    print('doctor: %s' % ('nothing found' if code == 0 else 'exit %d' % code))
    return code
