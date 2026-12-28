"""Folder suggestions for a path being typed on this computer: folder names only. A network
or device address is refused from the text alone, and a link is read before it is followed."""
import functools
import os
import re
import stat
import time

LIMIT = 12
#: entries looked at and seconds spent in one folder
LOOK = 5000
SECONDS = 1.0

NETWORK = 'Network and device addresses are not looked into.'
DEVICE = 'Device addresses are not looked into.'
PARTIAL = 'Type a whole path, from the drive or the root.'
MISSING = 'There is no such folder on that computer.'
UNREADABLE = 'That folder cannot be read.'

_LOCAL = re.compile(r'(?:\\\\\?|\\\?\?)\\(?:([A-Za-z]:.*)|Volume\{)', re.S)
_DEVICE = re.compile(r'(CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(COM|LPT)[0-9\u00b9\u00b2\u00b3])'
                     r' *([.:].*)?$', re.I)


def _home():
    return os.path.expanduser('~')


def split_typed(raw, isdir):
    """(folder to list, start of the name being typed) for a typed path."""
    if raw.endswith(('\\', '/')) or isdir(raw):
        return raw, ''
    return os.path.dirname(raw) or '.', os.path.basename(raw)


def drive_roots(isdir=None):
    isdir = isdir or os.path.isdir
    return [f'{d}:\\' for d in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ' if isdir(f'{d}:\\')]


def _remote(drive):
    """A drive letter mapped to a share."""
    if os.name != 'nt':
        return False
    import ctypes
    return ctypes.windll.kernel32.GetDriveTypeW(drive + '\\') == 4


def _away(path):
    """Why *path* (the text of a path or of a link's target) may not be touched, or None."""
    p = path.replace('/', '\\') if os.name == 'nt' else path
    if p.startswith(('\\\\', '//', '\\??\\')):
        return NETWORK
    drive = os.path.splitdrive(p)[0]
    return NETWORK if drive and _remote(drive) else None


def _device(path, link=False):
    """Why a path names a device and not a folder, on this computer or a server."""
    if os.name != 'nt':
        return None
    p = path.replace('/', '\\')
    if link and p[:8].upper() == '\\\\?\\UNC\\':     # how Windows writes a link to a share
        return None
    return DEVICE if p.startswith(('\\\\?\\', '\\\\.\\', '\\??\\')) else None


def _target(link):
    """What a link or junction points at: a drive without its `\\\\?\\` prefix, None for a
    mounted local volume, anything else as it is written."""
    t = os.readlink(link)
    local = _LOCAL.match(t)
    return local.group(1) if local else t


def _leads_away(path, hops=32, judge=_away, look=str):
    """Why some link along *path* may not be followed, or None."""
    drive, rest = os.path.splitdrive(path)
    at = drive + os.sep
    parts = [x for x in rest.replace(os.altsep or os.sep, os.sep).split(os.sep) if x]
    for i, part in enumerate(parts):
        at = os.path.join(at, part)
        try:
            st = os.lstat(look(at))
            if not (stat.S_ISLNK(st.st_mode) or getattr(st, 'st_file_attributes', 0) & 0x400):
                continue
            target = _target(look(at))
        except OSError:
            continue                    # absent, unreadable, or a reparse point that is no link
        if target is None:
            continue
        why = judge(target)
        if why is None:
            if not hops:
                return UNREADABLE
            whole = os.path.normpath(os.path.join(os.path.dirname(at), target, *parts[i + 1:]))
            why = _leads_away(whole, hops - 1, judge, look)
        return why
    return None


def unlookable(path):
    """Why a path Archeus was only told about may not be looked at, judged by its
    text and then by the links along it, or None."""
    return _away(path) or _leads_away(path)


def device_link(path):
    """Why a link along *path* leads to a device, or None. It reads the links, wherever they are."""
    return _leads_away(os.path.normpath(path), judge=functools.partial(_device, link=True))


def _refusal(raw, here=False):
    """Why the typed text is not looked into, from the text alone."""
    if '\0' in raw or len(raw) > 4096:
        return PARTIAL
    why = _device(raw) if here else _away(raw)
    if why:
        return why
    drive, rest = os.path.splitdrive(raw)
    if not os.path.isabs(raw) or (os.name == 'nt' and not drive):
        return PARTIAL
    if os.name == 'nt' and any(_DEVICE.match(x) for x in re.split(r'[\\/]', rest)):
        return DEVICE if here else NETWORK
    return None


def refused(raw):
    """Why a folder a person typed may not be looked at, from its text and then the links
    along it, or None."""
    return _refusal(raw) or _leads_away(os.path.normpath(raw))


def refused_here(raw):
    """Why a folder typed on this computer may not be opened, from the text alone. A network
    folder or a mapped drive may (Q511); a device address may not."""
    return _refusal(raw, here=True)


def _answer(dirs=(), more=0, exists=False, reason=None, cut=False):
    return {'dirs': list(dirs), 'more': more, 'exists': exists, 'reason': reason, 'cut': cut}


def suggest(text):
    """The child folders of what was typed: at most LIMIT, how many more, whether the typed
    text is a folder, why nothing is offered, and *cut* when not every entry was looked at."""
    text = text.strip()
    if not text:
        return _answer([_home()] + (drive_roots(lambda d: not _remote(d[:2]) and os.path.isdir(d))
                                 if os.name == 'nt' else []))
    raw = os.path.expanduser(text)      # variables stay as typed: their values are not ours to show
    why = refused(raw)
    if why:
        return _answer(reason=why)
    path = os.path.normpath(raw)
    exists = os.path.isdir(path)        # the path whose links were read, never the raw text
    base, partial = split_typed(raw, lambda _raw: exists)
    base, partial = os.path.normpath(base), partial.lower()
    found, cut, deadline = [], False, time.monotonic() + SECONDS
    try:
        with os.scandir(base) as entries:
            for n, e in enumerate(entries):
                if n >= LOOK or time.monotonic() > deadline:
                    cut = True
                    break
                if not e.name.lower().startswith(partial):
                    continue
                try:
                    e.name.encode('utf-8')
                    linked = e.is_symlink() or (
                        getattr(e.stat(follow_symlinks=False), 'st_file_attributes', 0) & 0x400)
                    if not (linked and _leads_away(e.path)) and e.is_dir():
                        found.append(e.name)
                except (OSError, UnicodeError):
                    continue
    except (FileNotFoundError, NotADirectoryError):
        return _answer(reason=MISSING)
    except OSError:
        return _answer(exists=exists, reason=UNREADABLE)
    found.sort(key=str.lower)
    return _answer([os.path.join(base, n) for n in found[:LIMIT]], max(0, len(found) - LIMIT),
                   exists, cut=cut)
