"""Pruning what Claude Code accumulates and never cleans up.

795 MB across three accounts on the machine this was written for — 495 MB of
`projects/` transcripts and 73 MB of `file-history/` snapshots in the default
account alone, with no surface anywhere that even reports it.

Three rules, in the order they matter:

1. **Dry run is the default.** `run()` reports what it WOULD delete and
   deletes nothing unless `apply=True` is passed explicitly.
2. **A referenced session is never touched.** archeus's own state names
   sessions — the recent list, the per-project last-session marker, and every
   `.name`/tag/checkpoint sidecar. Deleting a transcript those point at breaks
   archeus, not just Claude Code.
3. **Only ever inside a known account directory.** Every candidate path is
   checked to be under the account's own store before it is removed, so a bug
   in the walk cannot escape into the filesystem.
"""

import errno
import os
import stat
import time

from . import config as _c
from . import jsonstore

__all__ = ['run', 'DEFAULT_DAYS', 'PRUNABLE']

#: Claude Code's own `cleanupPeriodDays` default. Read from settings.json when
#: the user has set one, because the point is to follow THEIR policy.
DEFAULT_DAYS = 30

#: a retention above this is treated like Infinity: DEFAULT_DAYS, not an unbounded int
MAX_DAYS = 36500

#: what may be pruned, and what may not. `projects/` holds transcripts AND the
#: sidecars archeus writes, so it is pruned per file, never per directory.
PRUNABLE = ('file-history', 'paste-cache', 'shell-snapshots', 'session-env')


def policy_days(cfgdir=None):
    from . import hooks
    v = hooks._load(cfgdir).get('cleanupPeriodDays')
    if isinstance(v, bool):
        return DEFAULT_DAYS
    try:
        n = int(v)
    except (TypeError, ValueError, OverflowError):
        return DEFAULT_DAYS
    return DEFAULT_DAYS if n > MAX_DAYS else max(1, n)


def run(days=0, apply=False, cfgdir=None):
    """Report — and, with apply=True, delete — everything older than *days*.

    Returns {'days', 'applied', 'accounts': [...], 'bytes', 'files', 'kept'}.
    """
    # a negative age would put the cutoff in the future; capped so a huge age
    # cannot overflow the cutoff, and an infinite one still keeps everything
    days = min(max(0, days), MAX_DAYS)
    accounts = _c.all_config_dirs() if cfgdir is None else [('', cfgdir)]
    accounts = [(n, d) for n, d in accounts if d and os.path.isabs(d)]
    out = []
    total_bytes = total_files = kept = 0
    for name, d in accounts:
        limit = days or policy_days(d)
        cutoff = time.time() - limit * 86400
        try:
            referenced = _referenced_sessions(d)
        except _Unreadable as e:
            out.append({'account': name, 'dir': d, 'days': limit,
                        'bytes': 0, 'files': 0, 'kept_referenced': 0,
                        'stores': [], 'skipped': e.why, 'file': e.path})
            continue
        rows, size, n, k = _sweep(d, cutoff, referenced, apply)
        out.append({'account': name, 'dir': d, 'days': limit,
                    'bytes': size, 'files': n, 'kept_referenced': k,
                    'stores': rows})
        total_bytes += size
        total_files += n
        kept += k
    return {'days': days or DEFAULT_DAYS, 'applied': bool(apply),
            'accounts': out, 'bytes': total_bytes, 'files': total_files,
            'kept': kept}


class _Unreadable(Exception):
    """A reference file the sweep cannot trust: its account is skipped, not swept."""

    def __init__(self, path, why):
        super().__init__(path, why)
        self.path = path
        self.why = why


def _referenced_sessions(cfgdir):
    """Session ids archeus's own state points at. These are never candidates.

    Deliberately generous: a session named, tagged, or listed as recent stays
    regardless of age, because those are the ones the user came back for.
    The reference files are read with quarantine=False: this pass never moves
    one aside, because the next pass would find it gone and delete what it
    protected. Raises _Unreadable when one cannot be trusted, so nothing in
    that account is known to be unreferenced and the account is skipped.
    """
    ids = set()
    from . import store
    root = store.projects_root(cfgdir)
    lastpath = os.path.join(root, 'last-session.json')
    last, trusted = jsonstore.load_checked(lastpath, default=[], expect=(list, dict),
                                           quarantine=False)
    if not trusted:
        raise _Unreadable(lastpath, 'unreadable or wrong type')
    last_ids = set()
    for v in last.values() if isinstance(last, dict) else last:
        sid = v.get('session_id') if isinstance(v, dict) else v
        if isinstance(sid, str) and sid:
            last_ids.add(sid)
    if last and not last_ids:
        raise _Unreadable(lastpath, 'no session id in it')
    ids |= last_ids
    for proj in _subdirs(root, strict=True):
        for n in _listdir(proj, strict=True):
            # a .name or a tag entry means the user did something deliberate
            if n.endswith('.name'):
                ids.add(n[:-len('.name')])
        tagpath = os.path.join(proj, 'tags.json')
        tags, trusted = jsonstore.load_checked(tagpath, expect=dict, quarantine=False)
        if not trusted:
            raise _Unreadable(tagpath, 'unreadable or wrong type')
        ids.update(k for k, v in tags.items() if v)
    return ids


def _sweep(cfgdir, cutoff, referenced, apply, found=None):
    """*found*, a list, also receives (store, path, stat) of every file counted."""
    rows = []
    total = files = kept = 0
    for sub in PRUNABLE:
        size, n = _prune_tree(os.path.join(cfgdir, sub), cutoff, apply, cfgdir, referenced,
                              found)
        if n:
            rows.append({'name': sub, 'bytes': size, 'files': n})
        total += size
        files += n
    size, n, k = _prune_transcripts(cfgdir, cutoff, referenced, apply, found)
    if n:
        rows.append({'name': 'projects', 'bytes': size, 'files': n})
    return rows, total + size, files + n, kept + k


def _unlistable(err):
    if not isinstance(err, FileNotFoundError):
        raise err


def _real_child(parent, n):
    """A folder directly under *parent* that is not a link or junction.

    os.walk descends into a junction, which Python 3.10 does not report as a
    symlink, so the walk would count files that live outside the account.
    """
    child = os.path.join(parent, n)
    return os.path.isdir(child) and (
        os.path.normcase(os.path.realpath(child))
        == os.path.normcase(os.path.join(os.path.realpath(parent), n)))


def _prune_tree(path, cutoff, apply, cfgdir, referenced, found=None):
    size = files = 0
    # whoever takes the list must hear that a folder was not read; the sweep alone goes on
    for root, dirs, names in os.walk(path, onerror=None if found is None else _unlistable):
        dirs[:] = [d for d in dirs if _real_child(root, d)]
        if root == path:   # file-history/<session id>/: a referenced session keeps its snapshots
            dirs[:] = [d for d in dirs if d not in referenced]
        for n in names:
            p = os.path.join(root, n)
            if _dangling(p):
                if apply:
                    _remove(p, cfgdir)
                continue
            st = _stat(p)
            if st is None or st.st_mtime >= cutoff:
                continue
            if os.path.islink(p):
                if apply:
                    _remove(p, cfgdir)
                continue
            if apply and not _remove(p, cfgdir):
                continue
            if found is not None:
                found.append((os.path.basename(path), p, st))
            size += st.st_size
            files += 1
    return size, files


def _prune_transcripts(cfgdir, cutoff, referenced, apply, found=None):
    """`projects/` per FILE, never per directory: the same folders hold the
    sidecars archeus writes (names, tags, extra-paths, system prompts), and
    those are not size and are not disposable."""
    from . import store
    size = files = kept = 0
    for proj in _subdirs(store.projects_root(cfgdir)):
        for n in _listdir(proj):
            if not n.endswith('.jsonl'):
                continue
            sid = n[:-len('.jsonl')]
            if sid in referenced:
                kept += 1
                continue
            p = os.path.join(proj, n)
            if _dangling(p):
                if apply:
                    _remove(p, cfgdir)
                continue
            st = _stat(p)
            if st is None or st.st_mtime >= cutoff:
                continue
            if os.path.islink(p):
                if apply:
                    _remove(p, cfgdir)
                continue
            if not stat.S_ISREG(st.st_mode):
                continue
            if apply and not _remove(p, cfgdir):
                continue
            if found is not None:
                found.append(('projects', p, st))
            size += st.st_size
            files += 1
    return size, files, kept


def _remove(path, cfgdir):
    """Delete, but only from inside the account directory this sweep is for.
    True only when the file is gone, so the caller counts what was really freed."""
    try:
        root = os.path.normcase(os.path.realpath(cfgdir)) + os.sep
        # the link itself is removed, not its target: only the directory part is resolved
        target = os.path.join(os.path.realpath(os.path.dirname(path)), os.path.basename(path))
    except OSError as err:     # an unreachable drive: this file is kept, the run goes on
        _c.log.warning('diskgc: could not remove %s: %s', path, err)
        return False
    if not os.path.normcase(target).startswith(root):
        _c.log.error('diskgc: refusing to delete outside %s: %s', cfgdir, path)
        return False
    try:
        os.remove(path)
    except OSError as err:
        # Windows refuses to delete a read-only file: clear the flag and try once more
        if os.name != 'nt' or not isinstance(err, PermissionError):
            _c.log.warning('diskgc: could not remove %s: %s', path, err)
            return False
        try:
            mode = stat.S_IMODE(os.stat(path).st_mode)
            os.chmod(path, stat.S_IWRITE)
            os.remove(path)
        except OSError as again:
            try:
                os.chmod(path, mode)
            except (OSError, UnboundLocalError):
                pass
            _c.log.warning('diskgc: could not remove %s: %s', path, again)
            return False
    return True


def _dangling(p):
    # a link to nothing has no age to judge, and it points nowhere: it is always removable.
    # Only a missing target proves that; any other stat failure (access-denied, I/O, a
    # disconnected share) may be transient, so the link is kept.
    if not os.path.islink(p):
        return False
    try:
        os.stat(p)
    except OSError as e:
        return e.errno in (errno.ENOENT, errno.ENOTDIR)
    return False


def _stat(p):
    try:
        return os.stat(p)
    except OSError:
        return None


def _listdir(p, strict=False):
    """Entries of *p*. Lenient (empty on any OSError) for the candidate walk;
    strict for the reference pass, where a folder that cannot be listed may hold
    the names that protect its sessions, so it raises _Unreadable instead."""
    try:
        return os.listdir(p)
    except FileNotFoundError:
        return []
    except OSError as e:
        if strict:
            raise _Unreadable(p, 'cannot list folder: %s' % (e.strerror or e))
        return []


def _subdirs(p, strict=False):
    """Real folders directly under *p*. A link or junction resolves elsewhere,
    so comparing the resolved path catches it on every Python (os.path.isjunction
    is 3.12+ only)."""
    base = os.path.realpath(p)
    out = []
    for n in _listdir(p, strict):
        child = os.path.join(p, n)
        resolved = os.path.normcase(os.path.realpath(child))
        if os.path.isdir(child) and resolved == os.path.normcase(os.path.join(base, n)):
            out.append(child)
    return out
