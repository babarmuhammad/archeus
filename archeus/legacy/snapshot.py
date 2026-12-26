"""`archeus migrate snapshot | diff` (P22-H, step H2): the old stores that must not
be lost, copied once into the artifact store, exactly, without the secrets.

The walk and the categories are the inventory's. A and B are copied, D is hashed,
C and unknown files are only named. The manifest is written last, after every
blob was read back, so a run that stops leaves no snapshot. The manifest holds the
roots' real folder paths (LCM §7); every other path is redacted."""

import datetime
import hashlib
import json
import os
import re
from collections import Counter

from ..core.redact import SECRET, redact
from ..infra.artifacts import store
from . import inventory, secrets, sources

KIND = 'archeus-legacy-snapshot'
#: above this a file is referenced, not copied: the scan holds it in memory
COPY_MAX = 32 << 20
#: only ever appended to: copied up to what was there, not refused for growing
_LOGS = frozenset({'recall-hits', 'dirty-log', 'session-log'})
CHANGED = 'changed-during-snapshot'


class Failed(Exception):
    pass


def _once(path, upto):
    """(stat when opened, the bytes, stat after) of one read of *upto* bytes, or of the
    size the file has when opened; no bytes over the limit; None if it was swapped."""
    before = os.lstat(inventory._long(path))
    with inventory._open_read(path) as f:
        opened = os.fstat(f.fileno())
        if (opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino):
            return None
        n = opened.st_size if upto is None else upto
        data = None if n > COPY_MAX else f.read(n)
        return opened, data, os.fstat(f.fileno())


def _read(path, log):
    """(stat, bytes; None when over the limit) of two reads that agree, else None."""
    for _ in range(3):
        first = _once(path, None)
        if first is None:
            continue
        opened, data, after = first
        if data is None:
            return after, None
        second = _once(path, len(data))
        if second is None or len(data) != opened.st_size:
            continue
        again, data2, last = second
        if (hashlib.sha256(data).digest() != hashlib.sha256(data2).digest()
                or (opened.st_dev, opened.st_ino) != (again.st_dev, again.st_ino)):
            continue
        if log:
            if last.st_size < len(data):
                continue
            if last.st_size > len(data):            # still being written: whole lines only
                data = data[:data.rfind(b'\n') + 1]
                if not data:
                    continue
            return after, data
        if len({(s.st_size, s.st_mtime_ns) for s in (opened, after, again, last)}) == 1:
            return after, data
    return None


def _resolved(folder):
    return os.path.realpath(inventory._long(folder))


def _keep(item, path, entry, root):
    """Fill *item* from the file at *path*, storing what is copied."""
    name, category = entry['store'], entry['category']

    def left(classification, reason, **more):
        item.update(classification=classification, reason=reason, **more)

    def left_its_folder():
        # a folder above the file may have become a link since the walk
        return not inventory._within(_resolved(os.path.dirname(path)), root)

    def reference(reason):
        got = inventory._digest(path)
        if got is None:
            return left('excluded', 'it kept changing', status=CHANGED)
        if left_its_folder():
            return left('excluded', 'its folder now leads outside the source', status=CHANGED)
        st, sha = got
        left('reference-only', reason, size=st.st_size, mtime_ns=st.st_mtime_ns, sha256=sha)

    try:
        if category == 'D':
            return reference('category D')
        got = _read(path, name in _LOGS)
        if got is None:
            return left('excluded', 'it kept changing', status=CHANGED)
        st, data = got
        if left_its_folder():
            return left('excluded', 'its folder now leads outside the source', status=CHANGED)
        if data is None:
            return reference('over the %d byte copy limit' % COPY_MAX)
        out, where, reason = secrets.clean(data, settings=name == 'settings',
                                           name=entry['path'])
        if reason:
            return reference(reason)
    except FileNotFoundError:
        return left('excluded', 'it vanished', status='vanished')
    except OSError:
        return left('excluded', 'it could not be read', status='unreadable')
    item.update(mtime_ns=st.st_mtime_ns, blob=store.put(out))
    if secrets.encoding(data) != 'utf-8':
        item['encoding'] = secrets.encoding(data)
    if out != data:     # the source's size, offset or hash would tell the secret: not recorded
        item.update(classification='redacted', copy_size=len(out), redacted=where)
    else:
        item.update(classification='copied', size=len(out), sha256=item['blob'])
        if name in _LOGS:
            item['offset'] = len(out)
    parsed, pieces = secrets.pieces(name, out)
    if parsed:
        item['parsed'] = parsed
    elif pieces:
        item['pieces'] = [{'kind': k, 'at': at, 'blob': store.put(b)} for k, at, b in pieces]


def _item(kind, base, root, entry):
    item = {k: entry[k] for k in ('root', 'path', 'store', 'category', 'format', 'status')}
    category, status = entry['category'], entry['status']
    looked = {k: entry[k] for k in ('size', 'mtime_ns') if k in entry}
    if category in ('C', None):
        item.update(looked, classification='excluded',       # C has neither size nor time
                    reason='secret' if category else 'unsupported')
    elif status != 'ok':
        item.update(classification='excluded', reason='not read: %s' % status)
    elif entry['format'] == 'folder' or not sources.classify(kind, entry['path'])[2]:
        item.update(looked, classification='reference-only', reason='category D')
    else:
        _keep(item, os.path.join(base, *entry['path'].split('/')), entry, root)
    return item


def _masked_segment(name):
    """`redact` for one file or folder name, except that a token's head inside a word
    (`task-management`) is not a token there."""
    out, last, pos, matched = [], 0, 0, False
    while m := SECRET.search(name, pos):
        matched, at, group = True, m.start(), m.lastgroup or ''
        named = group == 'keep' or group.startswith('v')        # `password=`: the value is cut
        if not named and at and name[at - 1].isalnum() and name[at].isalnum():
            pos = at + 1
            continue
        kept = m.end(group) if group == 'keep' else m.start(group) if named else at
        out += name[last:kept], secrets.MASK
        last = pos = m.end()
    return ''.join(out) + name[last:] if matched else redact(name)


def _masked(path):
    return '/'.join(map(_masked_segment, path.split('/')))


def _name_safely(items):
    """No key in a file name reaches the manifest, not even as a hash (ADR-0045 §9);
    names that become one are numbered."""
    taken = set()
    for item in items:
        shown = name = _masked(item['path'])
        n = 1
        while (item['root'], name) in taken:
            n += 1
            name = '%s #%d' % (shown, n)
        taken.add((item['root'], name))
        item['path'] = name


def _alike(*sides):
    """(the function to a key's name without its number, those that several files share):
    the number says nothing about which file it is in another snapshot."""
    def plain(key):
        return (key[0], re.sub(r' #\d+$', '', key[1])) if secrets.MASK in key[1] else key
    return plain, {k for side in sides for k, n in Counter(map(plain, side)).items() if n > 1}


def _blobs(items):
    for i in items:
        yield from ([i['blob']] if 'blob' in i else [])
        yield from (p['blob'] for p in i.get('pieces', ()))


def _identity(manifest):
    """The snapshot's id: its canonical form without the time it was taken."""
    said = {k: v for k, v in manifest.items() if k not in ('id', 'created_at')}
    return hashlib.sha256(json.dumps(said, sort_keys=True, separators=(',', ':'))
                          .encode('ascii')).hexdigest()


def take(home, projects):
    """Take a snapshot: (the manifest's address, the manifest)."""
    roots, listed, notes, entries = inventory.scan(home, projects, None)
    where = {r[0]: (r[1], r[2]) for r in roots}
    listed = [dict(r, path=_masked(r['path']), at=where[r['id']][1]) for r in listed]
    try:
        real = {rid: _resolved(base) for rid, (_kind, base) in where.items()}
        items = [_item(*where[e['root']], real[e['root']], e) for e in entries]
        _name_safely(items)
        if not all(store.intact(sha) for sha in _blobs(items)):
            raise Failed('a copy did not read back from the store as it was written')
        manifest = {'kind': KIND, 'version': 1, 'roots': listed, 'notes': notes, 'items': items}
        manifest['id'] = _identity(manifest)
        manifest['created_at'] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        sha = store.put(inventory.encode(manifest))
        if not store.intact(sha):
            raise Failed('the manifest did not read back from the store')
    except OSError as e:
        raise Failed('the store could not be written (%s)' % e.__class__.__name__) from None
    return sha, manifest


def load(sha):
    try:
        manifest = json.loads(store.get(sha))
        if manifest['kind'] != KIND or manifest['id'] != _identity(manifest):
            raise ValueError
    except (OSError, ValueError, KeyError, TypeError):
        raise inventory.Refused('no inventory or snapshot at %.64s' % sha) from None
    return manifest


def _place(i):
    return '%s/%s' % (i['root'], i['path'])


def _line(i):
    more = ''
    if i.get('redacted'):
        more = '  redacted: ' + ', '.join(
            w['field'] if 'field' in w else 'line %d' % w['line'] for w in i['redacted'])
    for key in ('encoding', 'parsed', 'reason'):
        if key in i:
            more += '  %s: %s' % (key, i[key])
    return inventory._shown('%-14s %s  %-18s %s  %s%s' % (
        i['classification'], i['category'] or '-', i['store'],
        i.get('blob') or i.get('sha256') or '-', _place(i), more))


def summary(manifest):
    items = manifest['items']
    counts = ', '.join('%s %d' % (c, sum(i['classification'] == c for i in items))
                       for c in ('copied', 'redacted', 'reference-only', 'excluded'))
    return (['id %s: %d items, %s' % (manifest['id'], len(items), counts)]
            + ['note: ' + inventory._shown(n) for n in manifest['notes']]
            + [inventory._shown('%s: %s' % (i['status'], _place(i)))
               for i in items if i['status'] != 'ok']
            + [inventory._shown('not copied: %s  %s' % (_place(i), i['reason']))
               for i in items if i['category'] in ('A', 'B') and i['status'] == 'ok'
               and i['classification'] not in ('copied', 'redacted')])


def report(manifest):
    return (['%s  %s' % (r['id'], inventory._shown(r['path'])) for r in manifest['roots']]
            + [_line(i) for i in manifest['items']]
            + summary(manifest))


def _compared(manifest):
    """({root folder: root}, {(root folder, path): item})."""
    at = {r['id']: os.path.normcase(r['at']) for r in manifest['roots']}
    return ({at[r['id']]: r for r in manifest['roots']},
            {(at[i['root']], i['path']): i for i in manifest['items']})


def _content(item):
    return item.get('blob') or item.get('sha256')


def _answer(a, b):
    """What can be said of one file: never `unchanged` for content nobody hashed."""
    if CHANGED in (a['status'], b['status']):
        return 'changed'
    if _content(a) and _content(b):
        same = all(a[k] == b[k] for k in ('classification', 'status')) and _content(a) == _content(b)
        return 'unchanged' if same else 'changed'
    moved = any(k in a and k in b and a[k] != b[k] for k in ('size', 'mtime_ns'))
    return 'changed' if moved else 'not compared'


def diff(a, b):
    """A line per root only one snapshot looked at, then one per file of the others,
    then the counts."""
    (old_roots, old), (new_roots, new) = _compared(a), _compared(b)
    counts = dict.fromkeys(('unchanged', 'changed', 'new', 'gone', 'not compared'), 0)
    lines = [inventory._shown('not looked at in the %s snapshot: %s' % (which, roots[at]['path']))
             for which, roots, other in (('second', old_roots, new_roots),
                                         ('first', new_roots, old_roots))
             for at in sorted(roots.keys() - other.keys())]
    shared = old_roots.keys() & new_roots.keys()
    plain, crowded = _alike(old, new)
    for key in sorted(old.keys() | new.keys()):
        if key[0] not in shared:
            continue
        was, item = old.get(key), new.get(key)
        answer = ('not compared' if plain(key) in crowded else 'gone' if item is None
                  else 'new' if was is None else _answer(was, item))
        # a root's number can differ between the two: the second one's names the folder
        item, more = dict(item or was, root=new_roots[key[0]]['id']), ''
        if answer == 'changed':
            more = '  %s -> %s' % (_content(was) or '-', _content(item) or '-')
        elif answer == 'unchanged' and item['classification'] == 'redacted':
            more = '  (hidden values not compared)'
        counts[answer] += 1
        lines.append(inventory._shown('%-12s %s%s' % (answer, _place(item), more)))
    return lines + [', '.join('%s %d' % c for c in counts.items())]
