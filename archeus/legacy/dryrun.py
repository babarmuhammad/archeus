"""`archeus migrate dry-run` (P22-H step H4): the import, run into a database made for
this one run, and a report of it stored as an artifact. The live database is never
opened, and the database made here is removed afterwards."""

import contextlib
import errno
import json
import os
import sqlite3
import sys
import tempfile

from ..core.application import legacy as history
from ..core.domain import ids
from ..core.domain.values import Ref
from ..infra import paths
from ..infra.artifacts import store
from ..infra.db import Database, connection
from ..infra.db.migrate import MigrationError
from . import inventory, records, secrets, snapshot

KIND = 'archeus-legacy-dry-run'
_PREFIX = 'archeus-dryrun-'
#: gates of section 17 of the migration document that nothing here can judge, and
#: the step that will
_LATER = (('silent losses', 'H13'), ('conflicts', 'H8'), ('provenance', 'H13'),
          ('project files', 'cutover preparation'), ('rollback', 'H6'), ('determinism', 'H13'),
          ('readable', 'H13'), ('recoverable', 'H13'))


class NotAllowed(inventory.Refused):
    """The scratch place."""


class Failed(Exception):
    pass


def run(sha, tool_version, place=None):
    """(the report's address, the report) of the snapshot at *sha*. Raises what
    `legacy.prepare` raises, `NotAllowed` for *place* and `Failed` when the run
    could not be finished."""
    made, batches = history.prepare(sha, tool_version)    # refused before anything is made
    manifest = snapshot.load(sha)
    place = _allowed(place or paths.dryrun_dir(), manifest)
    try:
        os.makedirs(place, mode=0o700, exist_ok=True)
        _sweep(place)
        with _scratch(place) as folder:
            held = _import(os.path.join(folder, connection.DB_NAME), made, batches)
        found = _report(manifest, made, held)
        return store.put(inventory.encode(found)), found
    except (OSError, sqlite3.Error, MigrationError) as e:
        if getattr(e, 'errno', None) == errno.ENOSPC or 'disk is full' in str(e):
            raise Failed('there is not enough free disk space for the dry run') from None
        raise Failed('the dry run could not write its scratch database or its report (%s)'
                     % e.__class__.__name__) from None


def _allowed(place, manifest):
    """*place* resolved, unless it is the live database, its folder, or inside a source."""
    try:
        place = os.path.realpath(inventory._local(place))
    except inventory.Refused:
        raise NotAllowed('the scratch place is on a network or a device') from None
    live = os.path.realpath(connection.db_path())
    if os.path.normcase(place) in map(os.path.normcase, (live, os.path.dirname(live))):
        raise NotAllowed('the scratch place is the live database or its folder')
    for root in manifest['roots']:
        try:
            at = os.path.realpath(inventory._local(root['at']))
        except inventory.Refused:
            raise NotAllowed('a source folder of the snapshot now leads to a network or '
                             'device') from None
        # of the home itself only a few files of its own are a source, and Archeus's
        # usual place is inside it
        if (os.path.normcase(place) == os.path.normcase(at) if root['kind'] == 'home'
                else inventory._within(place, at)):
            raise NotAllowed('the scratch place is inside a source of the snapshot')
    return place


def _remove(folder):
    """Remove a scratch folder, its mark last, so that one which stays is still swept;
    say so when it stays."""
    try:
        for name in sorted(os.listdir(folder), key=lambda n: n == 'owner'):
            os.remove(os.path.join(folder, name))
        os.rmdir(folder)
    except FileNotFoundError:
        pass                            # another dry run is sweeping it too
    except OSError:
        print('the scratch folder dryrun/%s under Archeus’s home could not be removed and is '
              'still there, with the records of your history; the next dry run tries again'
              % os.path.basename(folder), file=sys.stderr)


def _sweep(place):
    """Remove what a killed dry run left: a folder with our name and mark that no
    process holds. Anything else stays."""
    for name in os.listdir(place):
        folder = os.path.join(place, name)
        try:
            if (not name.startswith(_PREFIX) or inventory._is_link(os.lstat(folder))
                    or not os.path.isfile(os.path.join(folder, 'owner'))):
                continue
            connection.hold(os.path.join(folder, 'lock')).close()
        except (OSError, sqlite3.Error):
            continue
        _remove(folder)


@contextlib.contextmanager
def _scratch(place):
    folder, lock = tempfile.mkdtemp(prefix=_PREFIX, dir=place), None
    try:
        lock = connection.hold(os.path.join(folder, 'lock'))
        with open(os.path.join(folder, 'owner'), 'wb'):     # marked only once it is locked
            pass
        yield folder
    finally:
        if lock:
            lock.close()
        _remove(folder)


def _import(path, made, batches):
    """What the run holds after the import into a new database at *path*. It takes the
    path and never asks for the default one."""
    db = Database.open(path)
    try:
        actor = Ref('user_device', ids.new_id('principal'))

        def run_command(command, kwargs, keyed):
            return db.writer.execute(command, dict(kwargs, actor=actor))

        history.record(run_command, made, batches)
        with db.read() as conn:
            return history.report(conn, made['id'])
    finally:
        db.close()


def _sources(manifest, held):
    """One line per source folder: what was found, recorded and kept."""
    shown = {r['id']: r['path'] for r in manifest['roots']}
    out = {}

    def line(folder):
        return out.setdefault(folder, {
            'folder': folder, 'classes': {}, 'found': 0, 'recorded': 0, 'mapped': None,
            'bytes_found': 0, 'bytes_kept': 0, 'unmeasured': 0})

    for f in held['folders']:
        line(f['folder']).update(classes=f['counts'], recorded=sum(f['counts'].values()))
    for item in manifest['items']:
        by = line(shown[item['root']])
        by['found'] += 1 + len(item.get('pieces', ()))
        # a redacted file's size in the source is not recorded: it would tell the secret
        size = item.get('size', item.get('copy_size'))
        if size is None:
            by['unmeasured'] += 1
            continue
        by['bytes_found'] += size
        if item['classification'] != 'excluded':
            by['bytes_kept'] += size
    return [out[f] for f in sorted(out)]


def _lost(sources):
    """How many entries of the manifest the import did not record."""
    return sum(s['found'] - s['recorded'] for s in sources)


def _gates(manifest, sources):
    def gate(name, result, step=None):
        return {'gate': name, 'result': result, 'step': step}

    bare = any(i['classification'] == 'excluded' and not i.get('reason') for i in manifest['items'])
    # `accounted` asks whether the manifest holds every record of the sources; nothing
    # here looks at a source, so it can only fail
    return [gate('accounted', 'failed') if _lost(sources)
            else gate('accounted', 'not checked', 'H13'),
            # a missing reason can be told now; `migrated` cannot until something maps
            gate('classified', 'failed') if bare else gate('classified', 'not checked', 'H13'),
            *(gate(name, 'not checked', step) for name, step in _LATER)]


def _report(manifest, made, held):
    """No time, no scratch path and nothing of a file's content: the same snapshot
    gives the same bytes."""
    items, sources = manifest['items'], _sources(manifest, held)
    gates = _gates(manifest, sources)
    results = {g['result'] for g in gates}
    return {'kind': KIND, 'version': 1, 'snapshot_id': made['snapshot_id'],
            'transform': records.TRANSFORM, 'tool_version': made['tool_version'],
            **{k: held[k] for k in ('records', 'kinds', 'left_out', 'unread', 'notes')},
            'sources': sources,
            'secrets': {
                'never_opened': sum(i['category'] == 'C' for i in items),
                'redacted_files': sum(i['classification'] == 'redacted' for i in items),
                'redacted_places': sum(len(i.get('redacted', ())) for i in items),
                'masked_names': sum(secrets.MASK in i['path'] for i in items)},
            'gates': gates,
            'answer': 'failed' if 'failed' in results else
                      'incomplete' if 'not checked' in results else 'passed'}


def load(sha):
    try:
        found = json.loads(store.get(sha))
        if found['kind'] != KIND:
            raise ValueError
    except (OSError, ValueError, KeyError, TypeError):
        raise inventory.Refused('no dry run at %.64s' % sha) from None
    return found


def verdict(found):
    failed = sum(g['result'] == 'failed' for g in found['gates'])
    unchecked = sum(g['result'] == 'not checked' for g in found['gates'])
    return '%s: %s, %d not checked in this step' % (
        found['answer'], '%d gates failed' % failed if failed else 'no checked gate failed',
        unchecked)


def report(found):
    def shown(text, *values):
        return inventory._shown(text % values)

    lines = [verdict(found),
             shown('snapshot %s, transform %s, tool version %s', found['snapshot_id'],
                   found['transform'], found['tool_version']),
             shown('would record %d source records: %s', found['records'],
                   ', '.join('%s %d' % k for k in sorted(found['kinds'].items())))]
    lost = _lost(found['sources'])
    lines.append(shown('%d entries of the snapshot’s manifest were not recorded', lost) if lost
                 else 'every entry of the snapshot’s manifest was recorded')
    for s in found['sources']:
        lines.append(shown(
            '%s  found %d, recorded %d, mapped to knowledge: not done in this step; '
            '%d of %d bytes copied or referenced, %d files of unknown size  (%s)',
            s['folder'], s['found'], s['recorded'], s['bytes_kept'], s['bytes_found'],
            s['unmeasured'], ', '.join('%s %d' % c for c in sorted(s['classes'].items()))))
    lines += [shown('%s: %s/%s  %s', x['classification'], x['folder'], x['path'], x['reason'])
              for x in found['left_out']]
    lines += [shown('copied whole, %s: %s/%s  no single record was taken out of it',
                    x['parsed'], x['folder'], x['path']) for x in found['unread']]
    lines.append(shown('secrets: %d files never opened, %d files redacted in %d places, '
                       '%d names masked', *(found['secrets'][k] for k in (
                           'never_opened', 'redacted_files', 'redacted_places',
                           'masked_names'))))
    lines += [shown('note: %s', n) for n in found['notes'] or ()]
    lines += [shown('gate %s: %s%s', g['gate'], g['result'],
                    ' (%s will)' % g['step'] if g['step'] else '') for g in found['gates']]
    return lines
