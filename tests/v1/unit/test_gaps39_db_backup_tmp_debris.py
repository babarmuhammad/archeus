"""T-3234: the backup sweep cleans the old temp name and never the one in use.

`backup()` writes under `<dest>.<pid>.<16 hex>.tmp` and renames it into place; the
only thing that ever removes that name is the `finally` at backup.py:78-80, which a
`SIGKILL`, an OOM kill, a power loss or a Ctrl-C inside `_replace_when_free`'s retry
sleep (backup.py:43-52, which sleeps *after* the copy is finished) does not run. The
sweep at the top of `backup` removes only `dest + '.tmp'`, the *previous* scheme's
name, and `daily()` prunes only names matching `PATTERN = archeus-(\\d{8})\\.db`
(backup.py:35, :91-93), which a temp name never matches. So every interrupted backup
leaves a complete copy of `archeus.db`, under a name nothing will ever match, in the
directory whose whole purpose is recovery.

The fix sweeps, in that same suppressed removal, names of today's shape whose pid+hex
part matches and whose mtime is older than `TMP_GRACE_S`. The grace test is what makes
it a sweep and not a race with a concurrent `daily()` of the same day (scheduler plus
`archeus backup`): probes 1 and 2 are the two sides of that, and any "fix" that removes
every matching name passes 1 and fails 2.

Rig: the source is a plain `sqlite3.connect(':memory:')` with one table and three rows
— `sqlite3.Connection.backup` needs nothing more. No Database, no migration, no
network. The two OS-level probes replace `backup.os` with a delegating proxy over the
real module (as in the artifact-store tests); the stdlib `os` is never patched.
"""

import os
import sqlite3
import time

import pytest

from archeus.infra.db import backup

ROWS = ('alpha', 'beta', 'gamma')


def _source():
    """A live-enough source for `Connection.backup`: one table, three rows."""
    src = sqlite3.connect(':memory:')
    src.execute('CREATE TABLE widget (id INTEGER PRIMARY KEY, name TEXT)')
    src.executemany('INSERT INTO widget (name) VALUES (?)', [(n,) for n in ROWS])
    src.commit()
    return src


def _temp_name(snapshot, pid, token):
    """A temp exactly in the shape backup.py:62-66 writes today."""
    return '%s.%d.%s.tmp' % (snapshot, pid, token)


def _drop(folder, snapshot, pid, token, *, age=None, size=4096):
    """Debris under today's temp name, aged `age` seconds (None = just written)."""
    path = os.path.join(folder, _temp_name(snapshot, pid, token))
    with open(path, 'wb') as fh:
        fh.write(b'x' * size)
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


# ── probe 1: dead debris goes ──

def test_debris_from_a_killed_writer_is_swept(tmp_path):
    """Backdated debris under today's temp name is removed by the next `daily()` of
    the same day, and the snapshot it sits beside is still a good copy."""
    src = _source()
    folder = str(tmp_path / 'backups')
    snapshot = os.path.basename(backup.daily(src, folder))
    assert backup.PATTERN.fullmatch(snapshot)
    orphan = _drop(folder, snapshot, 4242, 'a' * 16, age=86400)
    assert os.path.exists(orphan)

    again = backup.daily(src, folder)                       # same day, so the same dest

    assert again == os.path.join(folder, snapshot)
    assert _temps(folder) == []                             # red today: the debris survives
    assert sorted(os.listdir(folder)) == [snapshot]
    got = sqlite3.connect(again)
    try:
        assert [r[0] for r in got.execute('SELECT name FROM widget ORDER BY id')] == list(ROWS)
    finally:
        got.close()


# ── probe 2: live debris stays ──

def test_another_writers_in_progress_temp_is_left_alone(tmp_path, monkeypatch):
    """The same name with a fresh mtime is somebody's in-progress copy: the sweep
    must not touch it, and the run that follows must still rename its own temp.
    The pair with probe 1; an unconditional name sweep passes 1 and fails here."""
    src = _source()
    folder = str(tmp_path / 'backups')
    snapshot = os.path.basename(backup.daily(src, folder))
    live = _drop(folder, snapshot, 9999, 'b' * 16)          # age None: mtime is now
    real_replace = os.replace
    handed = []

    def replace(src_, dst_, *a, **kw):
        handed.append(src_)
        assert os.path.exists(src_), 'the temp handed to os.replace had been removed'
        return real_replace(src_, dst_, *a, **kw)

    monkeypatch.setattr(backup, 'os', _OsProxy(replace=replace))
    path = backup.daily(src, folder)                        # a concurrent daily() of the day
    monkeypatch.undo()

    assert handed, 'backup never renamed anything into place'
    assert path == os.path.join(folder, snapshot)
    assert os.path.exists(live)                             # red for a name sweep at large
    assert os.path.exists(path)
    assert _temps(folder) == [os.path.basename(live)]


# ── probe 3: a foreign file is never touched ──

def test_files_that_are_not_todays_temps_survive_the_sweep(tmp_path):
    """A plain file, another day's `.db.tmp` (old), and a hand-written migration
    snapshot all sit through probe 1's second `daily()`."""
    src = _source()
    folder = str(tmp_path / 'backups')
    snapshot = os.path.basename(backup.daily(src, folder))
    foreign = ['notes.txt', 'archeus-20200101.db.tmp',
               'migration-archeus-v1-to-v2-20200101-000000.db']
    for name in foreign:
        with open(os.path.join(folder, name), 'wb') as fh:
            fh.write(b'y' * 64)
    for name in ('archeus-20200101.db.tmp',):               # another day's, aged out
        os.utime(os.path.join(folder, name), (time.time() - 86400,) * 2)
    orphan = _drop(folder, snapshot, 4242, 'a' * 16, age=86400)

    backup.daily(src, folder)

    assert os.path.exists(orphan) is False                  # the sweep did run
    for name in foreign:
        assert os.path.exists(os.path.join(folder, name)), name
    assert sorted(os.listdir(folder)) == sorted(foreign + [snapshot])


# ── probe 4: an unreadable debris file does not stop the backup ──

def test_a_debris_file_that_cannot_be_still_lets_the_backup_through(tmp_path, monkeypatch):
    """`os.stat` raising PermissionError on the orphan (a permissions problem, a
    file another user owns) must not escape: the suppressed removal at :62-63 is the
    precedent — debris that cannot be removed must not stop a backup."""
    src = _source()
    folder = str(tmp_path / 'backups')
    snapshot = os.path.basename(backup.daily(src, folder))
    orphan = _drop(folder, snapshot, 4242, 'a' * 16, age=86400)
    real_stat = os.stat
    statted = []

    def stat(path, *a, **kw):
        if str(path) == orphan:
            statted.append(str(path))
            raise PermissionError(13, 'denied by test', str(path))
        return real_stat(path, *a, **kw)

    monkeypatch.setattr(backup, 'os', _OsProxy(stat=stat))
    try:
        path = backup.daily(src, folder)
    finally:
        monkeypatch.undo()

    assert statted == [orphan]                              # the sweep really reached the debris
    assert path == os.path.join(folder, snapshot)
    assert os.path.exists(path)
    assert os.path.getsize(path) > 0
    assert os.path.exists(orphan)                           # unreadable debris is left, not fatal


# ── probe 5: a green run leaves nothing ──

def test_a_clean_run_leaves_only_the_snapshot(tmp_path, monkeypatch):
    """One `daily()` on a clean folder leaves exactly one file, and the `finally` at
    :78-80 is what removes the temp of a run that never got to rename — so the sweep
    cannot be "simplified" into the only cleanup."""
    src = _source()
    folder = str(tmp_path / 'backups')

    path = backup.daily(src, folder)

    assert os.listdir(folder) == [os.path.basename(path)]

    def never_replaces(*a, **kw):
        raise OSError('replace refused (test)')

    monkeypatch.setattr(backup, '_replace_when_free', never_replaces)
    with pytest.raises(OSError):
        backup.backup(src, os.path.join(folder, 'archeus-19700101.db'))
    monkeypatch.undo()

    assert _temps(folder) == []                             # the finally, not the sweep
    assert sorted(os.listdir(folder)) == [os.path.basename(path)]
