"""The access entries of a protected run: what may be granted, a log written before each
write, and the removal of exactly what was logged. Nothing here writes an access list.

The writer is a constructor argument and no production one exists. Its two calls,
`apply(path, sid, access)` and `remove(path, sid)`, must both be harmless when repeated, and
`remove` when there is nothing to remove: a crash leaves the log naming an entry that may or
may not have been written.

The log, one file per principal beside the journals, is Core's only memory of what to remove.
The isolation record's `planned` and `applied` are never read for it.
"""
import json
import os
import stat

from claude_sessions import config

from ..infra import jsonstrict
from ..infra.paths import PRIVATE_DIR, ExecPaths, VerifyPaths, runtime_dir
from . import isolation as iso
from . import mxc, staging
from .isolation import IsolationUnavailable

ACCESSES = ('rw', 'rx')
SUFFIX = '.grants'


def _own_folders(key):
    """The folders Core makes for this principal alone; anything at or below them."""
    p = iso.principal(key)
    if p.kind == 'verify':
        return (os.path.dirname(VerifyPaths(p.owner_id, p.attempt).checkout),)
    e = ExecPaths(p.key)
    return (e.req, e.res, e.ctl, os.path.join(e.dir, PRIVATE_DIR))


def _grantable(path, access, own):
    """*path* normalised, or a refusal. The string checks come first, so a network or device
    path, or one outside, is refused without being looked at."""
    try:
        path = mxc._path(path)
        if access not in ACCESSES:
            raise mxc.MxcUnavailable('access %r' % (access,))
        if not any(mxc._within(path, folder) for folder in own):
            # a stage is shared by every execution, so none may write it
            if access != 'rx' or os.path.normcase(os.path.dirname(path)) != \
                    os.path.normcase(runtime_dir()):
                raise mxc.MxcUnavailable('not a folder Core made for this run')
            staging.verify(path)
        # links on the way and second names inside: an inherited entry would reach them
        mxc.scan_grant(path)
    except (mxc.MxcUnavailable, OSError) as err:
        raise IsolationUnavailable('grant_refused', '%s: %s' % (path, err)) from err
    return path


def _standing(path):
    """True when a folder stands at *path*, False when none does. A link at it or above it
    refuses: a removal through one would reach somewhere else."""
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
    return stat.S_ISDIR(info.st_mode)


class GrantLog:
    # ponytail: no lock; a principal's file is changed only under its own establishment or end
    def __init__(self, root, writer=None):
        self.root, self.writer = root, writer

    def apply(self, key, sid, grants):
        """Every row checked, then each logged and written in turn."""
        if self.writer is None or self.root is None:
            raise IsolationUnavailable('grant_writer', 'nothing here writes access entries')
        own = _own_folders(key)
        # once each: the one stage stands in two rows
        wanted = dict.fromkeys((_grantable(g.path, g.access, own), g.access) for g in grants)
        rows = self._read(key, sid)
        for path, access in wanted:
            row = {'path': path, 'access': access}
            if row not in rows:
                rows.append(row)
                self._write(key, sid, rows)
            try:
                self.writer.apply(row['path'], sid, row['access'])
            except IsolationUnavailable:
                raise
            except Exception as err:
                raise IsolationUnavailable('grant_write', '%s: %s' % (row['path'], err)) from err

    def remove(self, key, sid):
        """Exactly the logged (path, *sid*), each crossed off once it is gone. Every entry is
        tried; one that stays keeps its row and raises at the end."""
        if self.root is None:
            return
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
        if kept:
            first = kept[0]
            raise IsolationUnavailable(
                first.reason if isinstance(first, IsolationUnavailable) else 'grant_remove',
                ' | '.join(map(str, kept))) from first

    def _file(self, key):
        return os.path.join(self.root, iso.validated_profile(key) + SUFFIX)

    def _read(self, key, sid):
        """The logged rows. A file that cannot be read, is not exactly this shape or names
        another SID is refused, never taken for an empty one."""
        try:
            with open(self._file(key), encoding='utf-8') as f:
                d = json.load(f, object_pairs_hook=jsonstrict.no_repeated_keys)
            if set(d) != {'sid', 'entries'} or d['sid'] != sid:
                raise ValueError('not the log of %s' % sid)
            for row in d['entries']:
                if set(row) != {'path', 'access'} or row['access'] not in ACCESSES \
                        or mxc._path(row['path']) != row['path']:
                    raise ValueError('not an entry: %r' % (row,))
            return list(d['entries'])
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
