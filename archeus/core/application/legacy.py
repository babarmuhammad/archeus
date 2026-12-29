"""The copy of the old app's history into the database (P22-H step H3): a run and its
source records, through the writer, from a snapshot Core reads itself.

Ids come from what is recorded, so a run that stopped halfway is finished by running
it again, and the same snapshot twice writes nothing."""

import logging

from ...infra.db import rows
from ...infra.db.writer import NotFound
from ...legacy import inventory, records, snapshot
from ..domain import entities, ids
from ..domain.events import new_event
from ..domain.values import Ref

#: how many source records one command writes, so the writer is never held for long
BATCH = 100

log = logging.getLogger('archeus.core')


def start_run(tx, *, actor, run):
    if tx.get(entities.MigrationRun, run['id']) is None:
        tx.insert(entities.MigrationRun(**run), actor=actor)
        tx.append(new_event('migration.created', Ref('migration_run', run['id']), actor,
                            payload={'records': run['records']}))
        tx.transition(entities.MigrationRun, run['id'], 'SNAPSHOTTING', actor=actor,
                      reason='recording the sources of the snapshot')
    return {'state': tx.get(entities.MigrationRun, run['id']).entity.state}


def record_sources(tx, *, actor, run_id, batch):
    """*batch* is `records.build`'s; what is already there is left alone."""
    added = linked = 0
    for source_id, record, link in batch:
        link_id = ids.derived_id('run_source', run_id, source_id)
        if tx.get(entities.RunSource, link_id) is not None:
            continue
        if tx.get(entities.SourceRecord, source_id) is None:
            tx.insert(entities.SourceRecord(id=source_id, **record), actor=actor)
            added += 1
        tx.insert(entities.RunSource(id=link_id, run_id=run_id, source_id=source_id, **link),
                  actor=actor)
        linked += 1
    if linked:
        tx.append(new_event('migration.recorded', Ref('migration_run', run_id), actor,
                            payload={'added': added, 'linked': linked}))
    return {'added': added}


def finish_run(tx, *, actor, run_id):
    run = tx.get(entities.MigrationRun, run_id).entity
    if run.state == 'SNAPSHOTTING':
        # counted, not read: decoding every row would hold the writer for a whole snapshot
        held = tx.execute('SELECT COUNT(*) FROM %s WHERE run_id = ?'
                          % rows.table(entities.RunSource), (run_id,)).fetchone()[0]
        if held != run.records:
            raise ValueError('the run holds %d of its %d sources' % (held, run.records))
        tx.transition(entities.MigrationRun, run_id, 'SNAPSHOTTED', actor=actor,
                      reason='every source of the snapshot is recorded')
    return {'state': tx.get(entities.MigrationRun, run_id).entity.state}


def record(run_command, run, batches):
    """The import of what `prepare` gave, one `run_command(command, kwargs, keyed=)` a step:
    Core's route and the dry run both go through here. (state, added, already there)."""
    state = run_command(start_run, {'run': run}, keyed=False)['state']
    already, added = state != 'SNAPSHOTTING', 0
    if not already:
        for batch in batches:       # one command each: the writer is free in between
            added += run_command(record_sources, {'run_id': run['id'], 'batch': batch},
                                 keyed=False)['added']
        state = run_command(finish_run, {'run_id': run['id']}, keyed=True)['state']
    return state, added, already


def prepare(sha, tool_version):
    """(the run of the snapshot at *sha* of the artifact store, its source records in
    batches of `BATCH`). Every copy is read and every row built here, so a refusal
    comes before the first write. Raises `inventory.Refused` for no such snapshot and
    `records.Damaged` for one that lost a copy or says what no snapshot says."""
    manifest = snapshot.load(sha)
    try:
        found = records.build(manifest)
        run = {'id': ids.derived_id('migration_run', records.TRANSFORM, manifest['id']),
               'snapshot_id': manifest['id'], 'manifest_sha': sha,
               'extracted_at': manifest['created_at'], 'tool_version': tool_version,
               'schema_version': manifest['version'], 'records': len(found)}
        entities.MigrationRun(**run)
        for source_id, record, link in found:
            entities.SourceRecord(id=source_id, **record)
            entities.RunSource(id=ids.derived_id('run_source', run['id'], source_id),
                               run_id=run['id'], source_id=source_id, **link)
    except (KeyError, IndexError, TypeError, ValueError, AttributeError, RecursionError):
        log.exception('snapshot %s could not be read', sha)     # or the fault is in this code
        raise records.Damaged('its manifest is not one a snapshot writes') from None
    return run, [found[n:n + BATCH] for n in range(0, len(found), BATCH)]


def _notes(manifest_sha):
    """What the walk itself could not look at, read from the run's manifest; None when
    that artifact is gone or altered."""
    try:
        return [str(n) for n in snapshot.load(manifest_sha)['notes']]
    except (inventory.Refused, KeyError, TypeError):
        return None


def report(conn, run_id):
    """What the run holds, from where, and what was left out and why."""
    got = rows.get(conn, entities.MigrationRun, run_id)
    if got is None:
        raise NotFound(run_id)
    run = got.entity
    held = [rows.get(conn, entities.SourceRecord, link.entity.source_id).entity
            for link in rows.where(conn, entities.RunSource, run_id=run_id)]
    kinds, folders = {}, {}
    for r in held:
        kinds[r.record_kind] = kinds.get(r.record_kind, 0) + 1
        by = folders.setdefault(r.folder, {})
        by[r.classification] = by.get(r.classification, 0) + 1
    return {'id': run.id, 'state': run.state, 'snapshot_id': run.snapshot_id,
            'extracted_at': run.extracted_at, 'tool_version': run.tool_version,
            'records': len(held), 'kinds': kinds,
            'folders': [{'folder': f, 'counts': c} for f, c in sorted(folders.items())],
            'notes': _notes(run.manifest_sha),
            'unread': [{'folder': r.folder, 'path': r.path, 'parsed': r.parsed}
                       for r in held if r.record_kind == 'file' and r.parsed],
            'left_out': [{'folder': r.folder, 'path': r.path,
                          'classification': r.classification,
                          'reason': r.reason or r.status}
                         for r in held if r.record_kind == 'file'
                         and r.classification in ('excluded', 'reference-only')]}
