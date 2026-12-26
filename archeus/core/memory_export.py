"""`archeus memory export --project P --out FILE` (T-1072 export half, owner item 124):
a project's CONFIRMED knowledge as one markdown file, for a person or git to read.

It reads the database at the file (`connection.inspect`, as `archeus doctor` does)
and writes only FILE. Two exports of the same rows are byte-identical per host and per $HOME value: no clock,
no path, a fixed order. Every text goes through the redaction and the home-path
scrub that every other outbound text uses.
"""

import contextlib
import os
import secrets
import sqlite3
import sys

from ..infra.db import connection, rows
from . import homes as H
from . import redact
from .application import queries, resources
from .domain import entities
from .sessions.render import _CONTROL

#: sections in this order; a type with no confirmed item has no section
ORDER = entities.KNOWLEDGE_TYPES
FIELDS = (('id', 'id'), ('origin', 'origin'), ('observed', 'observed_at'),
          ('supersedes', 'supersedes_id'))


def _clean(text, homes):
    return H.scrub_shape(H.scrub_text(redact.redact(_CONTROL.sub('', text)), homes)) if text else ''


def _line(text):
    return ' '.join(_CONTROL.sub('', text).split())


def render(project, items, homes):
    """The markdown for a project view and its knowledge views (`queries.view` shape).
    Only CONFIRMED, unpurged items are written; the rest never leave the database."""
    live = sorted((i for i in items if i['state'] == 'CONFIRMED' and not i['purged']),
                  key=lambda i: (ORDER.index(i['type']), i['id']))
    out = ['# Memory of %s' % _line(_clean(project['name'], homes)), '',
           'Project `%s`. Confirmed knowledge only: %d items.' % (project['id'], len(live)), '']
    if not live:
        out += ['_No confirmed knowledge for this project yet._', '']
    kind = None
    for i in live:
        if i['type'] != kind:
            kind = i['type']
            out += ['## %s' % kind, '']
        out += ['### %s' % _line(_clean(i['title'], homes)), '']
        meta = [(label, _line(_clean(str(i[key]), homes))) for label, key in FIELDS if i[key]]
        if i['source_ref']:
            meta.append(('source', _clean('%s %s' % (i['source_ref']['kind'], i['source_ref']['id']), homes)))
        anchors = [i['anchors']] if isinstance(i['anchors'], str) else i['anchors']
        if anchors:
            meta.append(('anchors', ', '.join(_line(_clean(a, homes)) for a in anchors)))
        out += ['- %s: %s' % (label, value) for label, value in meta] + ['']
        if i['text']:
            out += [_clean(i['text'], homes).rstrip(), '']
    return '\n'.join(out).rstrip('\n') + '\n'


def _write(path, text):
    # POSIX opens `missing/../x` only if `missing` exists: resolve the directory first
    path = os.path.join(os.path.realpath(os.path.dirname(path) or '.'), os.path.basename(path))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = '%s.%s.tmp' % (path, secrets.token_hex(8))
    try:
        with open(tmp, 'x', encoding='utf-8', newline='\n') as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.remove(tmp)
        raise


def export(project_id, out):
    path = connection.db_path()
    if not os.path.isfile(path):
        print('no Archeus database here (Core has never run); nothing was written',
              file=sys.stderr)
        return 1
    conn = None
    try:
        conn = connection.inspect(path)
        conn.row_factory = sqlite3.Row
        project = rows.get(conn, entities.Project, project_id)
        if project is None:
            print('no project %s; nothing was written' % project_id, file=sys.stderr)
            return 2
        text = render(queries.view(project), queries.list_knowledge(conn, project_id),
                      resources.homes(conn, None, ()))
    except sqlite3.DatabaseError:
        print('not a readable Archeus database; nothing was written', file=sys.stderr)
        return 1
    finally:
        if conn is not None:
            conn.close()
    try:
        _write(out, text)
    except OSError as e:
        print('could not write %s: %s' % (out, e), file=sys.stderr)
        return 1
    print('wrote %s' % out)
    return 0
