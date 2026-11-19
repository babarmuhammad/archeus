"""T-2239: probes for the Qwen infra review (QWEN-REVIEW-T-2239), one strict xfail per finding."""

import errno
import os
import sqlite3
import threading
from datetime import datetime, timezone

import pytest

from archeus.core.application import commands
from archeus.core.domain import entities, events, ids
from archeus.core.domain.values import Ref
from archeus.infra import paths
from archeus.infra.artifacts import store
from archeus.infra.db import Database, backup, connection, rows
from archeus.infra.db.writer import UnrecordedMutation
from archeus.infra.eventlog import retention


def _actor():
    return Ref('user_device', ids.new_id('principal'))


def _open(tmp_path, name='a.db'):
    return Database.open(str(tmp_path / name))


def _seed_old_then_future_then_old(tx, *, mission_id, actor):
    for at in ('2001-01-01T00:00:00.000Z', '2099-01-01T00:00:00.000Z', '2001-01-02T00:00:00.000Z'):
        tx.append(events.new_event('mission.created', Ref('mission', mission_id), actor, at=at))


def _mint_only(tx, *, principal_id, actor):
    tx.insert_token(token_hash='a' * 64, kind='device', principal_id=principal_id,
                    scopes=['read'], actor=actor)


def _prune(tx, *, now):
    return retention.prune(tx, now=now)


@pytest.mark.xfail(strict=True, reason="retention.py:39 prune keeps everything from the first "
                   "event whose at is in the window, so one future-dated row pins every older "
                   "event after it")
def test_a_future_dated_event_does_not_pin_older_events(tmp_path):
    d = _open(tmp_path)
    try:
        d.writer.execute(_seed_old_then_future_then_old,
                         {'mission_id': ids.new_id('mission'), 'actor': _actor()})
        d.writer.execute(_prune, {'now': '2026-11-19T00:00:00.000Z'})
        with d.read() as r:
            left = r.execute('SELECT COUNT(*) FROM events').fetchone()[0]
        assert left == 1
    finally:
        d.close()


@pytest.mark.xfail(strict=True, reason="writer.py:167 insert_token never sets Tx.mutated, so a "
                   "command whose only effect is a token commits with no event")
def test_a_command_that_only_mints_a_token_is_refused(tmp_path):
    d = _open(tmp_path)
    try:
        pid = d.writer.execute(commands.register_principal, {'kind': 'system'})['id']
        with pytest.raises(UnrecordedMutation):
            d.writer.execute(_mint_only, {'principal_id': pid, 'actor': Ref('user_device', pid)})
    finally:
        d.close()


@pytest.mark.xfail(strict=True, reason="backup.py:48 both copies use dest + '.tmp'; the second "
                   "copy removes the first copy's open temp file")
def test_two_backups_to_one_destination_both_succeed(tmp_path):
    src = sqlite3.connect(':memory:')
    src.execute('CREATE TABLE t (x)')
    dest = str(tmp_path / 'bk' / 'snap.db')
    errors = []

    class Outer:
        def backup(self, target):
            try:
                backup.backup(src, dest)
            except Exception as e:
                errors.append(e)
            src.backup(target)

    backup.backup(Outer(), dest)
    assert errors == []


@pytest.mark.xfail(strict=True, reason="store.py:42 a failed os.replace re-raises and leaves the "
                   ".tmp copy in the artifact tree")
def test_a_failed_publish_leaves_no_temp_file(tmp_path, monkeypatch):
    home = str(tmp_path)

    def deny(src, dst):
        raise PermissionError(errno.EACCES, 'denied', dst)
    monkeypatch.setattr(store.os, 'replace', deny)
    with pytest.raises(PermissionError):
        store.put(b'payload', home)
    leftovers = [f for _, _, fs in os.walk(store.root(home)) for f in fs if f.endswith('.tmp')]
    assert leftovers == []


@pytest.mark.xfail(strict=True, reason="backup.py:58 daily's os.replace onto a day's file that a "
                   "reader holds open fails at once on Windows; store.put waits it out")
def test_daily_waits_out_a_reader_of_todays_copy(tmp_path):
    src = sqlite3.connect(':memory:')
    src.execute('CREATE TABLE t (x)')
    folder = str(tmp_path)
    day = datetime(2026, 11, 19, tzinfo=timezone.utc)
    first = backup.daily(src, folder, today=day)
    reader = open(first, 'rb')
    release = threading.Timer(0.5, reader.close)
    release.start()
    try:
        assert backup.daily(src, folder, today=day) == first
    finally:
        release.join()
        reader.close()


@pytest.mark.xfail(strict=True, reason="rows.py:150 a None in the exclusions makes 'NOT IN' "
                   "three-valued, so the query silently returns no rows")
def test_where_not_refuses_a_none_exclusion(tmp_path):
    d = _open(tmp_path)
    try:
        d.writer.execute(commands.create_mission,
                         {'actor': _actor(), 'title': 't', 'objective': 'o'})
        with d.read() as r:
            with pytest.raises(ValueError):
                rows.where_not(r, entities.Mission, 'state', [None])
    finally:
        d.close()


@pytest.mark.xfail(strict=True, reason="connection.py:69 a UNC home becomes file://server/..., "
                   "which SQLite rejects as an authority")
def test_a_unc_shaped_home_is_not_read_as_a_uri_authority():
    with pytest.raises(sqlite3.OperationalError) as err:
        connection.connect(r'\\nonlocal\share\archeus.db', readonly=True)
    assert 'authority' not in str(err.value)


@pytest.mark.xfail(strict=True, reason="paths.py:163 every OSError from the legacy probe is "
                   "swallowed, so an unreadable legacy directory silently picks the other layout")
def test_an_unreadable_legacy_directory_is_not_bypassed(tmp_path, monkeypatch):
    home = str(tmp_path / 'home')
    monkeypatch.setenv('ARCHEUS_HOME', home)
    pid, mid = ids.new_id('project'), ids.new_id('mission')
    legacy = os.path.normcase(os.path.join(home, 'worktrees', pid, mid, '_mission'))
    real_lstat = os.lstat

    def deny(p, *a, **k):
        if os.path.normcase(os.fspath(p)) == legacy:
            raise PermissionError(errno.EACCES, 'denied', p)
        return real_lstat(p, *a, **k)
    monkeypatch.setattr(paths.os, 'lstat', deny)
    with pytest.raises(PermissionError):
        paths.mission_worktree_path(pid, mid)


@pytest.mark.xfail(strict=True, reason="db/__init__.py:91 one pooled reader whose close raises "
                   "stops the drain and skips writer.close")
def test_a_failing_pooled_reader_still_stops_the_writer(tmp_path):
    d = _open(tmp_path)

    class Broken:
        def close(self):
            raise sqlite3.ProgrammingError('closed twice')
    d._idle.put(Broken())
    try:
        try:
            d.close()
        except Exception:
            pass
        assert not d.writer._thread.is_alive()
    finally:
        d.writer.close(drain=False)
