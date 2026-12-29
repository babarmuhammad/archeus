"""Backups through SQLite's online backup API, never a file copy.

Copying `archeus.db` while Core runs can capture a torn file (the WAL holds
committed pages the main file does not have yet); `Connection.backup()` copies a
consistent snapshot under a read lock and never writes to the source. Each copy
is built under a temporary name and moved into place, so a crash mid-backup
never leaves a truncated file with a backup's name.

Two kinds, two names, under `<ARCHEUS_HOME>/backups/` (target-architecture §5):

daily      `archeus-YYYYMMDD.db`. Re-taking it the same day refreshes that day's
           file; `daily()` keeps the newest 7 and prunes only names matching
           `PATTERN`. What triggers it is the scheduler's job (a later phase).
migration  `migration-archeus-vA-to-vB-YYYYMMDD-HHMMSS[-N].db`, taken before a
           schema migration touches anything. It is created without ever
           replacing an existing file (a hard link from the finished temp copy,
           which fails if the name is taken — then the next `-N` is tried), it
           never matches `PATTERN`, so daily retention cannot delete it, and
           nothing here deletes it: a migration backup is kept until the user
           removes it.
"""

import contextlib
import os
import re
import secrets
import sqlite3
import time
from datetime import datetime, timezone

from .. import paths
from .connection import read_only_uri

KEEP = 7
TMP_GRACE_S = 3600                          # a temp younger than this is somebody's
PATTERN = re.compile(r'archeus-(\d{8})\.db')
TMP_SUFFIX = r'\.\d+\.[0-9a-f]{16}\.tmp'     # backup()'s temp name: <dest>.<pid>.<hex16>.tmp
DAILY_TMP_PATTERN = re.compile(r'archeus-\d{8}\.db' + TMP_SUFFIX)
MIGRATION_PATTERN = re.compile(r'migration-archeus-v(\d+)-to-v(\d+)-(\d{8}-\d{6})(-\d+)?\.db')
MIGRATION_TMP_PATTERN = re.compile(MIGRATION_PATTERN.pattern + TMP_SUFFIX)  # a killed snapshot's


def backups_dir(home=None):
    return os.path.join(paths.archeus_home() if home is None else home, 'backups')


def _replace_when_free(src, dst):
    # Windows refuses to rename over a file a reader holds open; wait briefly, as store.put does
    deadline = time.monotonic() + 2
    while True:
        try:
            return os.replace(src, dst)
        except PermissionError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.1)


def _sweep_orphans(directory, name_pattern):
    """Remove temps matching *name_pattern* that are older than TMP_GRACE_S. Debris that
    cannot be removed never stops a backup."""
    cutoff = time.time() - TMP_GRACE_S
    with contextlib.suppress(OSError):
        for name in os.listdir(directory):
            if not name_pattern.fullmatch(name):
                continue
            orphan = os.path.join(directory, name)
            with contextlib.suppress(OSError):
                if os.stat(orphan).st_mtime < cutoff:       # a live writer's copy keeps its mtime
                    os.remove(orphan)


def backup(source, dest, *, replace=True):
    """Snapshot the database open on *source* (a sqlite3 connection) to *dest*.
    replace=False never overwrites: an existing *dest* raises FileExistsError,
    atomically (a hard link cannot land on a taken name)."""
    os.makedirs(os.path.dirname(os.path.abspath(dest)), mode=0o700, exist_ok=True)
    if not replace and os.path.exists(dest):
        raise FileExistsError(dest)
    stale = dest + '.tmp'                  # debris a killed writer left under the old name
    with contextlib.suppress(OSError):      # debris that cannot be removed must not stop the backup
        os.remove(stale)
    # and the debris under the *current* name: the `finally` below is the only other
    # removal of it, and a SIGKILL, an OOM kill, a power loss or a Ctrl-C inside
    # _replace_when_free's retry sleep never runs it; daily()'s retention matches
    # PATTERN only, so nothing else would ever remove it either.
    _sweep_orphans(os.path.dirname(os.path.abspath(dest)),
                   re.compile(re.escape(os.path.basename(dest)) + TMP_SUFFIX))
    tmp = '%s.%d.%s.tmp' % (dest, os.getpid(), secrets.token_hex(8))
    # created private before sqlite opens it: the umask never decides who reads a snapshot
    os.close(os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    try:
        target = sqlite3.connect(tmp)
        try:
            source.backup(target)
        finally:
            target.close()
        if replace:
            _replace_when_free(tmp, dest)
        else:
            # ponytail: needs hard links (NTFS/ext4/APFS); where they are missing the
            # backup fails loudly and a migration waiting on it does not run.
            os.link(tmp, dest)
    finally:
        with contextlib.suppress(OSError):
            os.remove(tmp)
    return dest


def daily(source, directory, *, today=None, keep=KEEP):
    """Today's `archeus-YYYYMMDD.db` in *directory*, then prune to the newest *keep*.
    Only daily backups and the temporary files of a backup that died are ever removed."""
    if keep < 1:
        raise ValueError('keep must be at least 1, got %r' % keep)
    day = (today or datetime.now(timezone.utc)).strftime('%Y%m%d')
    # debris of an earlier day's backup that died mid-copy; today's name is backup()'s own sweep
    _sweep_orphans(directory, re.compile(r'(?!%s\.)' % re.escape('archeus-%s.db' % day)
                                         + DAILY_TMP_PATTERN.pattern))
    _sweep_orphans(directory, MIGRATION_TMP_PATTERN)    # the next migration may never come
    path = backup(source, os.path.join(directory, 'archeus-%s.db' % day))
    names = sorted(f for f in os.listdir(directory) if PATTERN.fullmatch(f))
    for old in names[:-keep]:
        with contextlib.suppress(OSError):
            os.remove(os.path.join(directory, old))
    return path


def before_migration(source, directory, from_version, to_version, *, now=None):
    """The pre-migration snapshot, under a name no other backup can have and
    never over an existing file. Returns its path."""
    stem = 'migration-archeus-v%d-to-v%d-%s' % (
        from_version, to_version,
        (now or datetime.now(timezone.utc)).strftime('%Y%m%d-%H%M%S'))
    # each snapshot's name carries its own time, so backup()'s sweep of its own dest never
    # reaches the temp a killed one left, as large as the database
    _sweep_orphans(directory, MIGRATION_TMP_PATTERN)
    for n in range(1000):
        dest = os.path.join(directory, stem + ('-%d' % n if n else '') + '.db')
        try:
            return backup(source, dest, replace=False)
        except FileExistsError:
            continue
    raise FileExistsError('no free migration backup name for %s' % stem)


def restore(backup_path, dest):
    """Materialise a backup as a new database file at *dest*. Refuses to
    overwrite anything: restoring over a live database is not a primitive."""
    if os.path.exists(dest):
        raise FileExistsError('refusing to restore over an existing file: %s' % dest)
    source = sqlite3.connect(read_only_uri(backup_path), uri=True)
    try:
        return backup(source, dest, replace=False)
    finally:
        source.close()
