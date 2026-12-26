"""The access entries of a protected run: what may be granted, a log written before each
write, and the removal of exactly what was logged. Nothing here writes an access list.

The writer is a constructor argument and no production one exists. Its two calls,
`apply(path, sid, access)` and `remove(path, sid)`, must both be harmless when repeated, and
`remove` when there is nothing to remove: a crash leaves the log naming an entry that may or
may not have been written.

The log, one file per principal beside the journals, is Core's only memory of what to remove.
The isolation record's `planned` and `applied` are never read for it, and a log is found by its
name, with or without a record.

What this does not hold, and the real writer must: links are looked for before the writer is
called, not while it works; a folder no longer at its logged path counts as gone, also when it was
only renamed; two principals change the shared stage's list without excluding each other.
"""
import json
import os
import stat
import threading

from claude_sessions import config

from ..infra import jsonstrict
from ..infra.paths import PRIVATE_DIR, VERIFY_KEY, ExecPaths, VerifyPaths, runtime_dir
from . import isolation as iso
from . import mxc, staging
from .isolation import IsolationUnavailable

ACCESSES = ('rw', 'rx')
SUFFIX = '.grants'
#: the SID of an app container. The two SIDs under it that mean every one of them are refused
PACKAGE_PREFIX = 'S-1-15-2-'

_LOCKS, _LOCKS_GUARD = {}, threading.Lock()


def _lock(path):
    """One per log file, for every `GrantLog` of this process. It is the innermost lock: under
    it only the file is read and written and the writer is called, never `Isolation`."""
    with _LOCKS_GUARD:
        return _LOCKS.setdefault(os.path.normcase(path), threading.Lock())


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
    if any(mxc._within(path, folder) for folder in own):
        return path, False
    # a stage is shared by every execution, so none may write it
    if access != 'rx' or os.path.normcase(os.path.dirname(path)) != \
            os.path.normcase(runtime_dir()):
        raise mxc.MxcUnavailable('not a folder Core made for this run')
    return path, True


def _grantable(path, access, own):
    """*path* normalised, or a refusal."""
    try:
        path, stage = _named(path, access, own)
        if stage:
            staging.verify(path)
        # links on the way and second names inside: an inherited entry would reach them
        mxc.scan_grant(path)
    except (mxc.MxcUnavailable, OSError) as err:
        raise IsolationUnavailable('grant_refused', '%s: %s' % (path, err)) from err
    return path


def _standing(path):
    """True when a folder stands at *path*, False when nothing does. A link seen at it or above
    it refuses: a removal through one would reach somewhere else. A file there refuses too: only
    folders are granted, so what became of the entry is not known and its row stays."""
    chain = [path]
    while os.path.dirname(chain[-1]) != chain[-1]:
        chain.append(os.path.dirname(chain[-1]))
    for step in reversed(chain):
        try:
            info = os.lstat(step)
        except (FileNotFoundError, NotADirectoryError):
            return False
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
            raise IsolationUnavailable('grant_link', 'a link at %s' % step)
    if not stat.S_ISDIR(info.st_mode):
        raise IsolationUnavailable('grant_file', 'no folder but a file at %s' % path)
    return True


class GrantLog:
    def __init__(self, root, writer=None, *, derive=None):
        self.root, self.writer, self.derive = root, writer, derive

    def apply(self, key, sid, grants):
        """Every row checked, then each logged and written in turn."""
        self._require_container(key, sid)
        if self.writer is None or self.root is None:
            raise IsolationUnavailable('grant_writer', 'nothing here writes access entries')
        own = _own_folders(key)
        with _lock(self._file(key)):
            # once each: the one stage stands in two rows
            wanted = dict.fromkeys((_grantable(g.path, g.access, own), g.access) for g in grants)
            rows = self._read(key, sid)
            for path, access in wanted:
                row = {'path': path, 'access': access}
                if row not in rows:
                    rows.append(row)
                    self._write(key, sid, rows)
                    # an atomic write also answers True when another one replaced it
                    if self._read(key, sid) != rows:
                        raise IsolationUnavailable('grant_log', 'the row did not land')
                try:
                    self.writer.apply(row['path'], sid, row['access'])
                except IsolationUnavailable:
                    raise
                except Exception as err:
                    raise IsolationUnavailable('grant_write',
                                               '%s: %s' % (row['path'], err)) from err

    def remove(self, key, sid):
        """Exactly the logged (path, *sid*), each crossed off once it is gone. One that cannot
        be removed keeps its row, the others are still tried and it raises at the end; a log
        that cannot be rewritten ends the call at once."""
        self._require_container(key, sid)
        if self.root is None:
            return
        with _lock(self._file(key)):
            rows, kept = self._read(key, sid), []
            for path in dict.fromkeys(row['path'] for row in rows):
                try:
                    if _standing(path):
                        if self.writer is None:
                            raise IsolationUnavailable('grant_writer',
                                                       'nothing here removes access entries')
                        self.writer.remove(path, sid)
                except Exception as err:
                    kept.append(err)
                    continue
                rows = [row for row in rows if row['path'] != path]
                self._write(key, sid, rows)
            if not rows and self.stands(key):       # one that named nothing
                self._write(key, sid, rows)
        if kept:
            first = kept[0]
            raise IsolationUnavailable(
                first.reason if isinstance(first, IsolationUnavailable) else 'grant_remove',
                ' | '.join(map(str, kept))) from first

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
                if set(row) != {'path', 'access'} \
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
            elif not config.write_json_atomic(path, {'sid': sid, 'entries': rows}, mode=0o600):
                raise OSError('could not write %s' % path)
        except OSError as err:
            raise IsolationUnavailable('grant_log', str(err)) from err
