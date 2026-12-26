"""fyq1609 (owner decision Q329): a device token names the device it was issued for.

`tokens.device_id` (migration 0020) is set in the transaction that issues the token;
`queries.credential` reads the device by that id, never by "the oldest device of the
principal". A legacy token whose principal had several devices (or none) keeps NULL and
reads as no device, which `api.auth.live` refuses.
"""

import hashlib
import os
import shutil
import sqlite3

import pytest

from archeus.api import auth
from archeus.core.application import commands, queries
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.infra.db import Database, migrate


def _sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def _system():
    return Ref('system', ids.new_id('principal'))


@pytest.fixture
def db(archeus_home):
    d = Database.open()
    try:
        yield d
    finally:
        d.close()


def _register(db, actor, token, platform="web"):
    out = db.writer.execute(commands.register_device, dict(
        actor=actor, name='client', platform=platform, token_hash=token,
        scopes=('observe',)))
    return out


def _add_device(db, actor, principal_id, token, origin='paired'):
    """A second device of an existing principal, with its own token: the shape
    the old lookup could not tell apart (no commands path makes one today)."""
    def run(tx, **_):
        d = entities.Device(id=ids.new_id('device'), principal_id=principal_id, name='second',
                            platform='web', origin=origin, state='ACTIVE')
        tx.insert(d, actor=actor)
        tx.append(new_event('device.state_changed', Ref('device', d.id), actor,
                            payload={'to': 'ACTIVE'}))
        tx.insert_token(token_hash=token, kind='device', principal_id=principal_id,
                        scopes=('observe',), actor=actor, device_id=d.id)
        return d.id
    return db.writer.execute(run, {})


def _cred(db, token):
    with db.read() as c:
        return queries.credential(c, token)


def _update_tokens(db, sql, params):
    def run(tx, **_):
        tx.execute(sql, params)
    db.writer.execute(run, {})


# 1. a principal with two devices: the token of the second reads the second

def test_a_token_issued_for_the_second_device_of_a_principal_reads_that_device(db):
    actor = _system()
    first = _register(db, actor, _sha('first'), platform='desktop')
    principal = first['principal_id']
    second_id = _add_device(db, actor, principal, _sha('second'), origin='paired')

    got = _cred(db, _sha('second'))
    assert got['principal_id'] == principal
    assert got['device_id'] == second_id
    assert got['device_state'] == 'ACTIVE'
    assert got['device_origin'] == 'paired' and got['device_paired'] is True

    got_first = _cred(db, _sha('first'))
    assert got_first['device_id'] == first['device_id']


# 2. one device token per principal: each token reads its own device

def test_each_device_token_reads_its_own_device(db):
    actor = _system()
    a = _register(db, actor, _sha('a'), platform='tui')
    b = _register(db, actor, _sha('b'), platform='web')
    assert a['principal_id'] != b['principal_id']
    assert _cred(db, _sha('a'))['device_id'] == a['device_id']
    assert _cred(db, _sha('b'))['device_id'] == b['device_id']


# 3. issuing a device token stores its device; execution and node tokens do not

def test_issuing_a_device_token_stores_its_device_and_other_kinds_store_none(db):
    actor = _system()
    out = _register(db, actor, _sha('dev'))
    with db.read() as c:
        dev_row = c.execute('SELECT device_id FROM tokens WHERE token_hash = ?',
                            (_sha('dev'),)).fetchone()
    assert dev_row['device_id'] == out['device_id']

    def run(tx, **_):
        tx.append(new_event('principal.created', Ref('principal', out['principal_id']), actor,
                            payload={'kind': 'user_device', 'scopes': ['observe']}))
        tx.insert_token(token_hash=_sha('exec'), kind='execution', principal_id=out['principal_id'],
                        scopes=('observe',), actor=actor)
        tx.insert_token(token_hash=_sha('node'), kind='node', principal_id=out['principal_id'],
                        scopes=('observe',), actor=actor)
    db.writer.execute(run, {})
    with db.read() as c:
        kinds = {r['kind']: r['device_id'] for r in c.execute(
            'SELECT kind, device_id FROM tokens WHERE kind != ?', ('device',))}
    assert kinds == {'execution': None, 'node': None}


# 4. a legacy token with no device_id: no device fields, and the auth path refuses it

def test_a_token_without_device_id_reads_no_device_and_is_refused(db):
    actor = _system()
    out = _register(db, actor, _sha('legacy'))
    assert _cred(db, _sha('legacy'))['device_id'] == out['device_id']
    _update_tokens(db, 'UPDATE tokens SET device_id = NULL WHERE token_hash = ?', (_sha('legacy'),))

    got = _cred(db, _sha('legacy'))
    assert got['principal_id'] == out['principal_id']
    assert got['scopes'] == ('observe',)
    assert (got['device_id'], got['device_state'], got['device_origin'],
            got['device_paired']) == (None, None, None, None)
    # the device row itself is still ACTIVE: only the missing link makes it unusable
    assert auth.live(got, _sha('legacy')) is False


# 5. backfill and the migration: see the v19 tests below; the non-device kinds are pinned there

def _schema_at(tmp_path, upto):
    d = tmp_path / ('v%d' % upto)
    d.mkdir()
    for v, f, _sql in migrate.migrations():
        if v <= upto:
            shutil.copy(os.path.join(migrate.MIGRATIONS_DIR, f), str(d / f))
    return str(d)


def _raw(tmp_path):
    conn = sqlite3.connect(str(tmp_path / 'archeus.db'), isolation_level=None)
    conn.row_factory = sqlite3.Row
    return conn


STAMP = '2026-12-14T00:00:00Z'


def _principal(conn, pid):
    conn.execute('INSERT INTO principals (id, version, created_at, updated_at, created_by, '
                 'updated_by, body) VALUES (?, 1, ?, ?, ?, ?, ?)',
                 (pid, STAMP, STAMP, 'sys', 'sys', '{}'))


def _device(conn, did, pid):
    conn.execute('INSERT INTO devices (id, principal_id, state, version, created_at, updated_at, '
                 'created_by, updated_by, body) VALUES (?, ?, ?, 1, ?, ?, ?, ?, ?)',
                 (did, pid, 'ACTIVE', STAMP, STAMP, 'sys', 'sys', '{}'))


def _token(conn, h, kind, pid):
    conn.execute('INSERT INTO tokens (token_hash, kind, principal_id, scopes, created_at, '
                 'created_by, expires_at, revoked_at) VALUES (?, ?, ?, ?, ?, ?, NULL, NULL)',
                 (h, kind, pid, '["observe"]', STAMP, 'sys'))


def test_migration_20_backfills_only_single_device_principals_and_leaves_other_kinds_null(tmp_path):
    conn = _raw(tmp_path)
    assert migrate.migrate(conn, directory=_schema_at(tmp_path, 19)) == 19
    _principal(conn, 'principal_one')
    _device(conn, 'device_one', 'principal_one')
    _token(conn, 'h_one', 'device', 'principal_one')
    _token(conn, 'h_exec', 'execution', 'principal_one')
    _token(conn, 'h_node', 'node', 'principal_one')
    _principal(conn, 'principal_two')
    _device(conn, 'device_two_a', 'principal_two')
    _device(conn, 'device_two_b', 'principal_two')
    _token(conn, 'h_two', 'device', 'principal_two')
    _principal(conn, 'principal_none')
    _token(conn, 'h_none', 'device', 'principal_none')

    assert migrate.migrate(conn) == 20
    assert migrate.version(conn) == 20 == migrate.migrations()[-1][0]
    got = {r[0]: r[1] for r in conn.execute('SELECT token_hash, device_id FROM tokens')}
    assert got == {'h_one': 'device_one', 'h_exec': None, 'h_node': None,
                   'h_two': None, 'h_none': None}


def test_migration_20_runs_on_an_empty_database(tmp_path):
    conn = _raw(tmp_path)
    assert migrate.migrate(conn) == migrate.migrations()[-1][0] == 20
    cols = [r[1] for r in conn.execute('PRAGMA table_info(tokens)')]
    assert 'device_id' in cols
    assert conn.execute('SELECT COUNT(*) FROM tokens').fetchone()[0] == 0


# 6. the auth path: a device token is live only with its own device ACTIVE

def test_a_live_device_token_is_accepted_and_a_revoked_device_refused(db):
    actor = _system()
    _register(db, actor, _sha('ok'))
    cred = _cred(db, _sha('ok'))
    assert auth.live(cred, _sha('ok')) is True
    assert auth.live(dict(cred, device_state='REVOKED'), _sha('ok')) is False
