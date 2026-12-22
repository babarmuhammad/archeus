"""The next migration snapshot sweeps the temp of a killed migration snapshot."""

import os
import sqlite3
import time
from datetime import datetime, timezone

import pytest

from archeus.infra.db import backup

ROWS = ('alpha', 'beta', 'gamma')
HEX16 = 'a' * 16
STALE_S = 86400            # one day old: well past TMP_GRACE_S
RECENT_S = 60              # one minute old: well inside TMP_GRACE_S, somebody's


def _source():
    """A live-enough source for `Connection.backup`: one table, three rows."""
    src = sqlite3.connect(':memory:')
    src.execute('CREATE TABLE widget (id INTEGER PRIMARY KEY, name TEXT)')
    src.executemany('INSERT INTO widget (name) VALUES (?)', [(n,) for n in ROWS])
    src.commit()
    return src


def _temp_of(dest_basename, pid, token=HEX16):
    """The temp name `backup()` writes for that snapshot name (backup.py:88)."""
    return '%s.%d.%s.tmp' % (dest_basename, pid, token)


def _migration_dest(n_from=1, n_to=2, stamp='20200101-000000', suffix=''):
    """A migration snapshot name exactly in the shape backup.py builds."""
    return 'migration-archeus-v%d-to-v%d-%s%s.db' % (n_from, n_to, stamp, suffix)


def _drop(folder, dest_basename, pid, *, age=None, size=4096):
    """Debris under that temp name, aged `age` seconds (None = just written)."""
    path = os.path.join(folder, _temp_of(dest_basename, pid))
    with open(path, 'wb') as fh:
        fh.write(b'x' * size)
    if age is not None:
        os.utime(path, (time.time() - age,) * 2)
    return path


def _drop_snapshot(folder, dest_basename, *, age=None):
    """A *finished* snapshot: a real backup file under that name."""
    path = os.path.join(folder, dest_basename)
    src = _source()
    try:
        backup.backup(src, path)
    finally:
        src.close()
    if age is not None:
        os.utime(path, (time.time() - age,) * 2)
    return path


def _temps(folder):
    return sorted(f for f in os.listdir(folder) if f.endswith('.tmp'))


class _OsProxy:
    """Delegates to the real `os`; a test overrides one attribute. `backup.os` is
    replaced with this, never the stdlib module itself."""

    def __init__(self, **overrides):
        self.__dict__.update(overrides)

    def __getattr__(self, name):
        return getattr(os, name)


def _now(offset_seconds=0):
    return datetime.fromtimestamp(time.time() + offset_seconds, tz=timezone.utc)


def _snapshot(src, folder, *, stamp_now=None):
    return backup.before_migration(src, folder, 1, 2, now=stamp_now or _now())


def _assert_good_copy(path):
    got = sqlite3.connect(path)
    try:
        assert [r[0] for r in got.execute('SELECT name FROM widget ORDER BY id')] == list(ROWS)
    finally:
        got.close()


# ── probe 1: a stale migration temp goes with the next snapshot ──

def test_stale_migration_temp_is_removed_by_the_next_snapshot(tmp_path):
    """Debris of a killed migration snapshot, aged past TMP_GRACE_S, is removed by
    the next `before_migration()`; the new snapshot itself lands as a good copy."""
    src = _source()
    folder = str(tmp_path / 'backups')
    first = _snapshot(src, folder)
    old_dest = _migration_dest(stamp='20200101-000000')
    orphan = _drop(folder, old_dest, 4242, age=STALE_S)

    second = _snapshot(src, folder)

    assert os.path.exists(orphan) is False
    assert second != first and os.path.exists(second)
    _assert_good_copy(second)
    _assert_good_copy(first)
    assert _temps(folder) == []                             # no new debris either


# ── probe 2: a live writer's temp stays ──

def test_temp_of_a_live_process_survives_the_snapshot(tmp_path):
    """A migration temp with a fresh mtime is somebody's in-progress copy: the
    sweep's TMP_GRACE_S rule must leave it, and the snapshot that follows must
    still land. The pair with probe 1; a name sweep without the grace test
    passes probe 1 and fails here."""
    src = _source()
    folder = str(tmp_path / 'backups')
    _snapshot(src, folder)
    live = _drop(folder, _migration_dest(stamp='20200102-000000'), 9999)      # mtime now
    recent = _drop(folder, _migration_dest(stamp='20200103-000000'), 9998,
                   age=RECENT_S)                       # still inside the grace
    stale = _drop(folder, _migration_dest(stamp='20200104-000000'), 9997,
                  age=STALE_S)

    path = _snapshot(src, folder)

    assert os.path.exists(live)                             # red for a grace-less sweep
    assert os.path.exists(recent)
    assert os.path.exists(stale) is False                   # the sweep really ran
    assert os.path.exists(path)
    _assert_good_copy(path)


# ── probe 3: finished snapshots and unrelated files are not the sweep's business ──

def test_finished_snapshots_and_unrelated_files_stay(tmp_path):
    """Aged *finished* `migration-*.db` files, an aged daily backup, an aged
    *daily* temp (daily()'s business, not before_migration's), a plain file and
    near-miss names all sit through a sweep that does remove its intended
    orphan."""
    src = _source()
    folder = str(tmp_path / 'backups')
    _snapshot(src, folder)
    keep = [
        _drop_snapshot(folder, _migration_dest(stamp='20190101-000000'), age=STALE_S),
        _drop_snapshot(folder, _migration_dest(stamp='20190102-000000', suffix='-3'),
                       age=STALE_S),
    ]
    daily = _drop_snapshot(folder, 'archeus-20200101.db', age=STALE_S)
    daily_temp = _drop(folder, 'archeus-20200102.db', 7777, age=STALE_S)      # daily()'s own debris
    with open(os.path.join(folder, 'notes.txt'), 'wb') as fh:
        fh.write(b'y' * 64)
    near_miss = [
        'migration-notes.db.%d.%s.tmp' % (7777, HEX16),        # migration-ish, wrong shape
        _migration_dest(stamp='20190103-000000') + '.tmp',     # the *old* scheme's name
    ]
    for name in near_miss:
        with open(os.path.join(folder, name), 'wb') as fh:
            fh.write(b'z' * 64)
        os.utime(os.path.join(folder, name), (time.time() - STALE_S,) * 2)
    orphan = _drop(folder, _migration_dest(stamp='20190104-000000'), 4242, age=STALE_S)

    _snapshot(src, folder)

    assert os.path.exists(orphan) is False                  # the sweep did run
    for path in keep + [daily, daily_temp]:
        assert os.path.exists(path), path
    for name in near_miss + ['notes.txt']:
        assert os.path.exists(os.path.join(folder, name)), name


# ── probe 4: debris that cannot be removed does not stop the snapshot ──

def test_unremovable_debris_does_not_stop_the_snapshot(tmp_path, monkeypatch):
    """`os.remove` raising on an aged orphan (permissions, another user) must not
    escape: debris that cannot be removed must not stop a backup — the same rule
    the daily sweep already follows."""
    src = _source()
    folder = str(tmp_path / 'backups')
    _snapshot(src, folder)
    orphan = _drop(folder, _migration_dest(stamp='20200105-000000'), 4242, age=STALE_S)
    real_remove = os.remove
    removed = []

    def remove(path, *a, **kw):
        if str(path) == orphan:
            removed.append(str(path))
            raise PermissionError(13, 'denied by test', str(path))
        return real_remove(path, *a, **kw)

    monkeypatch.setattr(backup, 'os', _OsProxy(remove=remove))
    try:
        path = _snapshot(src, folder)
    finally:
        monkeypatch.undo()

    assert removed == [orphan]                              # the sweep really reached it
    assert os.path.exists(path)
    _assert_good_copy(path)
    assert os.path.exists(orphan)                           # unreadable debris is left, not fatal


# ── probe 5: a green run still leaves nothing behind ──

def test_a_clean_migration_snapshot_leaves_no_temp(tmp_path, monkeypatch):
    """The `finally` in `backup()` still cleans a run that fails to rename, so
    the sweep stays a debris-collector and not the only cleanup."""
    src = _source()
    folder = str(tmp_path / 'backups')

    def never_link(*a, **kw):
        raise OSError('link refused (test)')

    monkeypatch.setattr(backup, 'os', _OsProxy(link=never_link))
    with pytest.raises(OSError):
        _snapshot(src, folder)
    monkeypatch.undo()

    assert _temps(folder) == []


def test_the_migration_temp_pattern_itself():
    """The sweep's pattern matches the temp shape and nothing else: a finished
    snapshot, a daily temp and a wrong-shape migration name must not match."""
    pattern = backup.MIGRATION_TMP_PATTERN
    assert pattern.fullmatch(_temp_of(_migration_dest(), 4242))
    assert pattern.fullmatch(_temp_of(_migration_dest(suffix='-3'), 4242))
    assert not pattern.fullmatch(_migration_dest())                       # finished: never
    assert not pattern.fullmatch('archeus-20200101.db.%d.%s.tmp' % (4242, HEX16))
    assert not pattern.fullmatch(_migration_dest() + '.tmp')              # old scheme
    assert not pattern.fullmatch(_temp_of('migration-notes.db', 7777))
