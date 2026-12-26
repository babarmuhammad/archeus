"""The access entries of a protected run: what may be granted, a log written before each
write, and the removal of exactly what was logged. Nothing here writes an access list.

The writer is a constructor argument (`appcontainer_acl.AclWriter`; nothing in the product builds
one). `open(path)` and `find(identity, near)` give an open folder with `id`, `path`,
`grant(sid, access)` and `revoke(sid, again=)`, all harmless when repeated: a crash leaves the log
naming an entry that may or may not have been written.

The log, one file per principal beside the journals, is Core's only memory of what to remove.
The isolation record's `planned` and `applied` are never read for it, and a log is found by its
name, with or without a record. A row holds the folder's file system identity and removal goes by
it, so a renamed folder is still cleared; one that cannot be found keeps its row and is reported.

One principal's log, and one folder's list, is changed by one caller at a time, across every Core
on this home, and no wait for that is longer than `LOCK_WAIT_S`.
"""
import contextlib
import json
import os
import re
import time

from claude_sessions import config

from ..infra import discovery, jsonstrict
from ..infra.paths import PRIVATE_DIR, VERIFY_KEY, ExecPaths, VerifyPaths, runtime_dir
from . import isolation as iso
from . import mxc, relay_build, staging
from .isolation import IsolationUnavailable

ACCESSES = ('rw', 'rx')
SUFFIX = '.grants'
#: the SID of an app container. The two SIDs under it that mean every one of them are refused
PACKAGE_PREFIX = 'S-1-15-2-'

#: how long a caller waits for a log or a folder another caller has
LOCK_WAIT_S = 10.0
_IDENTITY = re.compile(r'[0-9a-f]{16}-[0-9a-f]{32}\Z')


@contextlib.contextmanager
def _locked(path):
    """A lock of the system's on *path*, seen by every Core on this home and every thread, and
    freed when its holder dies. The file stays: removing it would let a waiter lock a file
    nobody else opens. Taken log first, folder second; under them only the log is read and
    written and the writer is called, never `Isolation`."""
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    except OSError as err:
        raise IsolationUnavailable('grant_log', str(err)) from err
    try:
        deadline = time.monotonic() + LOCK_WAIT_S
        while True:
            try:
                discovery._try_lock(fd)
                break
            except OSError as err:
                if time.monotonic() >= deadline:
                    raise IsolationUnavailable('grant_busy', path) from err
                time.sleep(0.02)
    except BaseException:
        os.close(fd)
        raise
    lock = discovery.CoreLock(fd)
    try:
        yield
    finally:
        lock.release()


def _flush(path):
    """Flushed under its own name: the rename is to be on disk before the entry it names."""
    for target, flags in ((path, os.O_RDWR), (os.path.dirname(path), os.O_RDONLY)):
        if target == path or os.name != 'nt':       # Windows opens no folder this way
            fd = os.open(target, flags)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)


def _stem(key):
    """The log's file name without its suffix, which gives the principal back."""
    return iso.principal(key).key.replace('/', '.')


def _own_folders(key):
    """The folders Core makes for this principal alone; anything at or below them."""
    p = iso.principal(key)
    if p.kind == 'verify':
        return (os.path.dirname(VerifyPaths(p.owner_id, p.attempt).checkout),)
    e = ExecPaths(p.key)
    return (e.req, e.res, e.ctl, os.path.join(e.dir, PRIVATE_DIR))


def _named(path, access, own):
    """*path* normalised and whether it is a stage, or `MxcUnavailable`. Strings only, so a
    network or device path, or one outside, is refused without being looked at."""
    path = mxc._path(path)
    if access not in ACCESSES:
        raise mxc.MxcUnavailable('access %r' % (access,))
    # spelled as Core made it: whether another case names the same folder is the file system's
    # to say, so none is taken for it
    if any(path == f or path.startswith(f + os.sep) for f in map(os.path.normpath, own)):
        return path, False
    # a stage is shared by every execution, so none may write it
    if access != 'rx' or os.path.dirname(path) != os.path.normpath(runtime_dir()):
        raise mxc.MxcUnavailable('not a folder Core made for this run')
    return path, True


def _grantable(path, access, own):
    """*path* normalised, or a refusal."""
    try:
        path, stage = _named(path, access, own)
        if stage and os.path.basename(path) == 'relay-' + relay_build.SOURCE_SHA256:
            relay_build._checked(path)          # no manifest: its hash, written at the build
        elif stage:
            staging.verify(path)
        # links on the way and second names inside: an inherited entry would reach them
        mxc.scan_grant(path)
    except (mxc.MxcUnavailable, OSError) as err:
        raise IsolationUnavailable('grant_refused', '%s: %s' % (path, err)) from err
    return path


class GrantLog:
    def __init__(self, root, writer=None, *, derive=None):
        if writer is not None and root is None:
            raise ValueError('a writer of access entries has nowhere to log them')
        self.root, self.writer, self.derive = root, writer, derive

    def apply(self, key, sid, grants):
        """Every row checked, then each logged and written in turn."""
        self._require_container(key, sid)
        if self.writer is None:
            raise IsolationUnavailable('grant_writer', 'nothing here writes access entries')
        own = _own_folders(key)
        with _locked(self._file(key) + '.lock'):
            # once each: the one stage stands in two rows
            wanted = dict.fromkeys((_grantable(g.path, g.access, own), g.access) for g in grants)
            rows = self._read(key, sid)
            for path, access in wanted:
                try:
                    with self.writer.open(path) as folder, self._held(folder):
                        row = {'path': path, 'access': access, 'id': folder.id}
                        if row not in rows:
                            rows.append(row)
                            self._write(key, sid, rows)
                        folder.grant(sid, access)
                except IsolationUnavailable:
                    raise
                except Exception as err:
                    raise IsolationUnavailable('grant_write', '%s: %s' % (path, err)) from err

    def remove(self, key, sid):
        """This *sid*'s entry off every logged folder, found by identity, each crossed off once
        it is gone. One that cannot be removed keeps its row, the others are still tried and it
        raises at the end; a log that cannot be rewritten ends the call at once."""
        self._require_container(key, sid)
        if self.root is None:
            return
        with _locked(self._file(key) + '.lock'):
            rows, kept = self._read(key, sid), []
            for ident in dict.fromkeys(row['id'] for row in rows):
                logged = [row['path'] for row in rows if row['id'] == ident]
                try:
                    self._remove_one(ident, sid, logged)
                except IsolationUnavailable as err:
                    kept.append((err.reason, '%s: %s' % (logged[0], err.detail)))
                except mxc.MxcUnavailable as err:
                    # what a removal reaches through a link made while the run worked is unknown
                    kept.append(('grant_scan', str(err)))
                except Exception as err:
                    kept.append(('grant_remove', '%s: %s' % (logged[0], err)))
                else:
                    rows = [row for row in rows if row['id'] != ident]
                    self._write(key, sid, rows)
            if not rows and self.stands(key):       # one that named nothing
                self._write(key, sid, rows)
        if kept:
            raise IsolationUnavailable(kept[0][0], ' | '.join(why for _, why in kept))

    def _remove_one(self, ident, sid, logged):
        if self.writer is None:
            raise IsolationUnavailable('grant_writer', 'nothing here removes access entries')
        with self.writer.find(ident, self.root) as folder, self._held(folder):
            mxc.scan_grant(folder.path)
            folder.revoke(sid, again=folder.path in logged)

    def _held(self, folder):
        """The folder's list to this caller alone: the shared stage is every run's."""
        return _locked(os.path.join(self.root, folder.id + '.lock'))

    def stands(self, key):
        """Is there a log for this principal? Only "no such file" says there is none."""
        if self.root is None:
            return False
        try:
            os.lstat(self._file(key))
        except FileNotFoundError:
            return False
        except OSError:
            pass
        return True

    def principals(self):
        """`(keys, strays)`: the principals that have a log, and the names that are no
        principal's."""
        keys, strays = [], []
        try:
            names = [] if self.root is None else os.listdir(self.root)
        except FileNotFoundError:
            names = []
        for name in names:
            if not name.endswith(SUFFIX):
                continue
            stem = name[:-len(SUFFIX)]
            key = VERIFY_KEY + stem[len('verify.'):] if stem.startswith('verify.') else stem
            try:
                named = _stem(key) == stem
            except (IsolationUnavailable, ValueError):
                named = False
            (keys if named else strays).append(key if named else name)
        return keys, strays

    def _require_container(self, key, sid):
        """One app container's, and this principal's: the writer must never be handed a SID
        that opens a folder to anyone else."""
        if not (isinstance(sid, str) and sid.startswith(PACKAGE_PREFIX) and sid != PACKAGE_PREFIX
                and sid not in iso.APP_PACKAGE_SIDS
                and self.derive is not None and sid == self.derive(key)):
            raise IsolationUnavailable('grant_sid', 'not the container of %s: %r' % (key, sid))

    def _file(self, key):
        return os.path.join(self.root, _stem(key) + SUFFIX)

    def _read(self, key, sid):
        """The logged rows. A file that cannot be read, is not exactly this shape or names
        another SID is refused, never taken for an empty one."""
        try:
            with open(self._file(key), encoding='utf-8') as f:
                d = json.load(f, object_pairs_hook=jsonstrict.no_repeated_keys)
            if set(d) != {'sid', 'entries'} or d['sid'] != sid:
                raise ValueError('not the log of %s' % sid)
            if type(d['entries']) is not list:
                raise ValueError('the entries are no list')
            own = _own_folders(key)
            for row in d['entries']:
                # what could not be granted is not removed either: the writer touches neither
                if set(row) != {'path', 'access', 'id'} or not _IDENTITY.match(row['id']) \
                        or _named(row['path'], row['access'], own)[0] != row['path']:
                    raise ValueError('not an entry: %r' % (row,))
            return d['entries']
        except FileNotFoundError:
            return []
        except (OSError, ValueError, TypeError, RecursionError) as err:
            raise IsolationUnavailable('grant_log', str(err)) from err

    def _write(self, key, sid, rows):
        path = self._file(key)
        try:
            if not rows:
                os.remove(path)
            elif config.write_json_atomic(path, {'sid': sid, 'entries': rows}, mode=0o600):
                _flush(path)
            else:
                raise OSError('could not write %s' % path)
        except OSError as err:
            raise IsolationUnavailable('grant_log', str(err)) from err
