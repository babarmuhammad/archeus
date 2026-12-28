"""The source records a snapshot gives (P22-H step H3): one per item and one per
logical piece. Reads the artifact store only."""

import hashlib
import json
import os

from ..core.domain import ids, instants
from ..infra.artifacts import store
from . import secrets

#: part of every record's id: a change of what a record holds makes new records
TRANSFORM = 'record.v1'
#: the longest id or time of an old record that is kept beside its hash
KEY_MAX = 200


class Damaged(Exception):
    """A copy the manifest cites is missing or is not what it says."""


def _read(sha):
    try:
        return store.get(sha)
    except (OSError, ValueError):
        raise Damaged('a copy in the snapshot is missing or altered') from None


def _said(data, codec):
    """(the old record's own id, its own time), where it has them. The name field is not
    taken (an old id may still spell one). Unchecked text: a short id and a real time."""
    try:
        found = json.loads(data.decode(codec))
        key = found.get('id')
        key = key if isinstance(key, str) and len(key) <= KEY_MAX else ''
        when = next((found[k] for k in ('created_at', 'ended_at')
                     if isinstance(found.get(k), str) and len(found[k]) <= KEY_MAX
                     and instants.instant(found[k])), None)
    except (ValueError, AttributeError, RecursionError):
        return '', None
    return key, when


def build(manifest):
    """[(id, record fields, link fields)] in the manifest's order."""
    roots = {r['id']: r for r in manifest['roots']}
    out, seen = [], {}
    for item in manifest['items']:
        for at, record in _of(item):
            root = roots[item['root']]
            record.update(source_kind='legacy', folder=root['path'], path=item['path'],
                          store=item['store'], category=item['category'],
                          format=item.get('format'), classification=item['classification'],
                          status=item['status'])
            said = json.dumps([os.path.normcase(root['at']), record], sort_keys=True)
            seen[said] = nth = seen.get(said, 0) + 1
            out.append((ids.derived_id('source_record', TRANSFORM, said, nth), record,
                        {'at': at, 'mtime_ns': item.get('mtime_ns'),
                         'file_sha256': item.get('sha256') or item.get('blob')}))
    return out


def _of(item):
    """(place in the file, what the record holds of its own) for the file and each piece."""
    whole = _read(item['blob']) if 'blob' in item else None
    if item.get('pieces'):
        # cut again from the copy itself: each piece is the one the manifest names
        cut = secrets.pieces(item['store'], whole)[1]
        if item['pieces'] != [{'kind': k, 'at': at, 'blob': hashlib.sha256(b).hexdigest()}
                              for k, at, b in cut]:
            raise Damaged('its pieces are not the ones its copy holds')
    yield '', {'record_kind': 'file', 'reason': item.get('reason'), 'sha256': item.get('sha256'),
               'blob': item.get('blob'), 'size': item.get('size', item.get('copy_size')),
               'redacted': item.get('redacted', []), 'encoding': item.get('encoding'),
               'parsed': item.get('parsed')}
    for piece in item.get('pieces', ()):
        data = _read(piece['blob'])
        key, when = _said(data, item.get('encoding', 'utf-8'))
        yield piece['at'], {'record_kind': piece['kind'], 'record_key': key,
                            'sha256': piece['blob'], 'blob': piece['blob'], 'size': len(data),
                            'encoding': item.get('encoding'), 'observed_at': when}
