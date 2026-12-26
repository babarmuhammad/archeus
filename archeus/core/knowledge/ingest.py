"""Meeting-note import, before the command (context-and-knowledge §8): read the
file, keep it as an artifact, and name and date the meeting. The decision
candidates in it come later, from the knowledge worker's call (P6).

The date is the file's own: an ISO date in its name, or in its first lines. A
file with neither is refused rather than dated by its mtime. An import path may
opt in to undated notes (`allow_undated`, P7 D2): the meeting is then imported
with no date — never the clock's or the file's — and Archeus asks for it
(§8: "date parsed from the file or asked"). `read_notes` alone still refuses.
"""

import os
import re
from datetime import date

from ...infra.artifacts import store as artifacts
from ..application import knowledge as K
from ..redact import redact
from ..sessions.render import _CONTROL
from ..world import inspection

#: the largest notes file imported (the API's own body cap)
MAX_NOTES_BYTES = 1 << 20
#: the longest meeting name kept (the knowledge schemas' name cap)
MAX_NAME = 200
#: Q121: a lone `v`/`V` before the date is a version tag (release-V2024-01-31), not a letter (Q108)
# a letter right after the date refuses it, except the `T` of an ISO time (2026-05-04T10:00)
_DATE = re.compile(r'(?<![0-9.])(?<!(?<![A-Za-z])[vV])([0-9]{4})-([0-9]{2})-([0-9]{2})(?![0-9]|(?![Tt][0-9])[A-Za-z])')


def _glued(m):
    return m.string[m.start() - 1:m.start()].isalpha()


def _real(m):
    try:
        date(*map(int, m.groups()))
    except ValueError:
        return False
    return True


def under_roots(path, roots):
    """Is *path* one of *roots* or inside one? Links and '..' are resolved first. A root
    that bounds nothing (`/`, a drive root) is skipped, not matched as a prefix of everything."""
    if not isinstance(path, str):
        return False
    key = inspection.known_key(path)
    for k in map(inspection.known_key, roots):
        k = k.rstrip(os.sep)
        if not k or (len(k) == 2 and k[1] == ':'):
            continue                                    # '' or a drive root: bounds nothing
        if key == k or key.startswith(k + os.sep):
            return True
    return False


def read_notes(path, held_at=None, *, allow_undated=False):
    """{name, held_at, sha256, size, path}; raises ValueError for what cannot
    be a meeting's notes. `held_at` is None only with `allow_undated`."""
    if not (isinstance(path, str) and os.path.isfile(path)):
        raise ValueError('not a file')
    try:
        with open(path, 'rb') as f:
            data = f.read(MAX_NOTES_BYTES + 1)
    except OSError as err:
        raise ValueError('notes cannot be read: %s' % err) from err
    if len(data) > MAX_NOTES_BYTES:
        raise ValueError('notes over %d bytes' % MAX_NOTES_BYTES)
    text = data.decode('utf-8-sig')
    stem = os.path.splitext(os.path.basename(path))[0]
    heading = next((_CONTROL.sub('', ln[2:]).strip() for ln in text.splitlines()
                    if ln.startswith('# ')), '')
    name = redact(heading or _DATE.sub(lambda m: '' if _real(m) else m.group(0), stem).strip(' -_')
                  or stem)[:MAX_NAME]
    if held_at == '':
        raise ValueError('held_at is empty; give a date or none')
    if held_at is not None:
        m = _DATE.fullmatch(held_at) if isinstance(held_at, str) else None
        if m is None or not _real(m):
            raise ValueError('held_at is not a real date: %r' % (held_at,))
    if held_at is None:
        found = [x for x in [*_DATE.finditer(stem), *_DATE.finditer('\n'.join(text.splitlines()[:5]))]
                 if _real(x)]
        m = min(found, key=_glued, default=None)
        if m is None and not allow_undated:
            raise ValueError('no date in the file name or its first lines; give held_at')
        held_at = None if m is None else '%s-%s-%s' % m.groups()
    return {'name': name, 'held_at': held_at, 'sha256': artifacts.put(data), 'size': len(data),
            'path': os.path.abspath(path)}


def import_file(db, actor, path, project_id=None, held_at=None, idempotency_key=None,
                allow_undated=False):
    n = read_notes(path, held_at, allow_undated=allow_undated)
    return db.writer.execute(K.import_meeting, {
        'actor': actor, 'name': n['name'], 'held_at': n['held_at'], 'notes_sha256': n['sha256'],
        'notes_size': n['size'], 'imported_from': n['path'], 'project_id': project_id},
        idempotency_key=idempotency_key)
