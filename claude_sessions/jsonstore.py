"""Reading a JSON state file without destroying it.

Seven modules had each written the same three lines: open, `json.load`,
`except Exception: return {}`. That silently turns a corrupt file into the
default value — and every one of these files is then written back, so the
first truncated write is also the last time the data exists. The memory graph,
the usage cache and the settings file were all one interrupted write away from
being erased with no trace.

A file that is absent is a normal empty state. A file that is present and
unparseable is a fault: it is moved aside as `<name>.corrupt-<ts>` and
reported, never overwritten in place.
"""

import codecs
import copy
import io
import json
import os
import time

from . import textdecode

__all__ = ['load', 'save', 'refused']

#: paths whose most recent read found a corrupt file, and where it was moved
last_corruption = {}

#: paths whose most recent read failed with an OS error (locked, no access)
unreadable = set()
#: the subset of `unreadable` that is an OS error, which a save may retry (a parse fault is not retried)
_os_error = set()
#: why each path in `unreadable` is refused, named in the refusal event
_reason = {}


def _texts(raw):
    """The candidate texts of a state file, best first: UTF-16 with a BOM, else every BOM-less UTF-16
    reading by score (a NUL byte is never in UTF-8 JSON, and is valid UTF-8 itself, so it is tested
    first), else UTF-8 with or without a BOM."""
    if raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return [raw.decode('utf-16')]
    if b'\x00' in raw:
        readings = sorted(textdecode.bomless_utf16_readings(raw), key=lambda r: -r[0])
        if readings:
            return [text for _score, text in readings]
    return [raw.decode('utf-8-sig')]


def parse(raw):
    """The parsed JSON of a state file: the first candidate text that json accepts. When none does,
    the error of the best candidate is raised, so the caller quarantines the file."""
    first_error = None
    for text in _texts(raw):
        try:
            return json.load(io.StringIO(text))
        except ValueError as e:
            first_error = first_error or e
    raise first_error


def load(path, default=None, *, expect=dict, quarantine=True):
    """Parsed JSON from *path*, or a copy of *default* when absent or corrupt.

    *expect* is the type the caller relies on — a file holding a list where a
    dict was expected is as unusable as a truncated one, and is treated the
    same way.
    """
    return load_checked(path, default, expect=expect, quarantine=quarantine)[0]


def load_checked(path, default=None, *, expect=dict, quarantine=True):
    """As load(), and also whether the read itself can be trusted: (data, trusted).

    trusted is False when this read found the file corrupt, of the wrong type,
    unreadable, or absent although an earlier read had moved it aside (its
    contents are then unknown, not empty). The verdict is decided inside this
    call, so another thread's read cannot change it afterwards.
    """
    if default is None and expect is not None:
        default = expect()
    key = os.path.abspath(path)
    try:
        with open(path, 'r', encoding='latin-1', newline='') as f:
            raw = f.read().encode('latin-1')   # the exact bytes; parse picks the encoding
        data = parse(raw)
    except FileNotFoundError:
        unreadable.discard(key)
        _os_error.discard(key)
        return _copy(default), key not in last_corruption
    except OSError:
        unreadable.add(key)
        _os_error.add(key)
        _reason[key] = 'is a directory' if os.path.isdir(path) else 'open error'
        return _copy(default), False
    except Exception:
        _corrupt(path, key, quarantine)
        return _copy(default), False
    if expect is not None and not isinstance(data, expect):
        _corrupt(path, key, quarantine)
        return _copy(default), False
    unreadable.discard(key)
    _os_error.discard(key)
    last_corruption.pop(key, None)
    return data, True


def save(path, data):
    # the file holds state this process could not read or move aside: writing
    # would replace the last copy of it
    key = os.path.abspath(path)
    _clear_if_absent(path, key)
    if key in unreadable:
        _refuse(path, key)
        return False
    # lazy: config.load_settings calls load() at import time, so a module-level
    # import here is a cycle
    from . import config as _c
    ok = _c.write_json_atomic(path, data)
    if ok:
        last_corruption.pop(key, None)    # the path holds the caller's good copy now, not the corrupt one
    return ok


def refused(path):
    """True when *path* must not be written because its last read failed.

    For writers that check before they write: records the same refusal event save() does,
    and, like save(), a path whose file is gone since that failed read is cleared and passes.
    """
    key = os.path.abspath(path)
    _clear_if_absent(path, key)
    if key not in unreadable:
        return False
    _refuse(path, key)
    return True


def _clear_if_absent(path, key):
    # shared by save() and refused(): only a file that is gone now clears the flag:
    # one readable again holds state the caller never saw, and the data in hand was
    # built on the default. An OS error is retried; a parse fault (not in _os_error) is not.
    if key in _os_error and _absent(path):
        unreadable.discard(key)
        _os_error.discard(key)


def _refuse(path, key):
    try:
        from . import events     # lazy: config imports jsonstore at import time, and events imports config
        # the last TWO components: two accounts each hold a settings.json, and the
        # events dedupe key is (src, message shape) (events.py:111, the detail is not in
        # it), so a basename-only message makes the second refusal look like a repeat of the first.
        where = os.path.join(os.path.basename(os.path.dirname(path)), os.path.basename(path))
        events.record('jsonstore', 'refused to overwrite %s: %s' % (
            where, _reason.get(key, 'unreadable')), level='warn', detail=path)
    except Exception:       # the refusal stands even if the event log throws
        pass


def _copy(default):
    return copy.deepcopy(default)


def _absent(path):
    # only "no such entry" is absence: any other stat failure means the file may still be there
    try:
        os.lstat(path)
    except (FileNotFoundError, NotADirectoryError):
        return True
    except OSError:
        return False
    return False


def _corrupt(path, key, quarantine):
    # without a move the bad file stays where it is, so a save must refuse it too
    _os_error.discard(key)
    if not quarantine:
        unreadable.add(key)
        _reason[key] = 'unparseable or wrong type, kept in place'
    elif _quarantine(path):
        unreadable.discard(key)


def _quarantine(path):
    stamp = int(time.time())
    dest = '%s.corrupt-%d' % (path, stamp)
    n = 1
    while os.path.exists(dest):
        dest = '%s.corrupt-%d-%d' % (path, stamp, n)
        n += 1
    outcome = ''
    try:
        os.replace(path, dest)
        # the copy keeps the mode it had: a file an editor left 0644 holds secrets (the API key)
        try:
            os.chmod(dest, 0o600)
        except OSError:
            pass
    except FileNotFoundError:
        dest = ''                       # gone since the read: nothing was moved
        # the file may have reappeared and no one read that copy: refuse the
        # path as an OS error, so save() clears the flag only once it is absent
        gone = os.path.abspath(path)
        unreadable.add(gone)
        _os_error.add(gone)
        outcome = '(gone since the read)'
    except (OSError, ValueError):
        dest = ''
        unreadable.add(os.path.abspath(path))
        _reason[os.path.abspath(path)] = 'could not be moved aside'
        # an OS error is retried like the other OS errors (_clear_if_absent): a file gone
        # later must not leave the path refused for good (fyq1582)
        _os_error.add(os.path.abspath(path))
        outcome = '(move failed)'
    last_corruption[os.path.abspath(path)] = dest
    # `last_corruption` is in-memory, so the one thing a user needs to know
    # about — a state file moved aside — used to die with the process.
    try:
        from . import events     # lazy: see _refuse
        events.record('jsonstore', 'moved a corrupt state file aside',
                      detail='%s -> %s' % (path, dest or outcome))
    except Exception:
        pass
    return dest
