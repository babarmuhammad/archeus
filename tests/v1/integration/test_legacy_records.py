"""`archeus migrate import --records-only` and `report <run>` (P22-H step H3): a run and
its source records in the database. Made-up homes and made-up keys only."""

import json
import os
import time

import pytest

from archeus.api import routes
from archeus.cli import main as cli
from archeus.core.context import assemble
from archeus.core.domain import entities, ids
from archeus.infra.artifacts import store
from archeus.infra.db import migrate, rows
from archeus.legacy import snapshot
from v1.integration.test_fyq1815_paired_admin import TUNNEL, _as, _paired
from v1.legacy_home import FAKE_KEY, LegacyHome, write
from v1.unit.test_fyq1609_token_device import _principal, _raw, _schema_at

pytestmark = pytest.mark.core(remote_hosts=(TUNNEL,))

ENTITY = {'id': 'e-1', 'name': 'made-up module', 'type': 'module', 'summary': 'words-kept-private'}
LESSON = {'id': 'lesson:s:0', 'type': 'lesson', 'name': 'a title', 'summary': 'a lesson',
          'created_at': '2026-01-02T03:04:05Z'}
GRAPH = {'schema_version': 3, 'entities': [ENTITY, LESSON],
         'relations': [{'source': 'e-1', 'target': 'e-1', 'type': 'uses'}]}
# no id, and a time that is not one: neither is taken for a key or a time
PLAIN = {'name': 'a title-kept-private', 'type': 'module', 'created_at': 'not a time'}
GRAPH['entities'].append(PLAIN)
EPISODE = {'session_id': 's', 'ended_at': '2026-01-03T00:00:00Z', 'title': 'did a thing'}


@pytest.fixture
def legacy():
    home = LegacyHome()
    memory = os.path.join(home.projects[0], '.archeus', 'memory')
    write(os.path.join(memory, 'graph.json'), json.dumps(GRAPH).encode())
    # twice the same entry: two records, not one
    write(os.path.join(memory, 'worklog.json'), json.dumps([EPISODE, EPISODE]).encode())
    return home


def taken(legacy):
    return snapshot.take(legacy.home, legacy.projects)


def post(tc, sha, **kw):
    return tc.http('POST', '/v1/migrations', body={'snapshot': sha, 'idempotency_key': ids.new_ulid()},
                   **kw)


def held(tc, cls):
    with tc.core.db.read() as conn:
        return [r.entity for r in rows.where(conn, cls)]


def shows_home(legacy, said):
    """Whether *said* spells the home folder, either way round or as JSON escapes it."""
    return any(h in said for h in (legacy.home, legacy.home.replace('\\', '/'),
                                   legacy.home.replace('\\', '\\\\')))


def events(tc):
    with tc.core.db.read() as conn:
        return [(r['type'], r['payload']) for r in conn.execute(
            "SELECT type, payload FROM events WHERE type LIKE 'migration.%' ORDER BY seq")]


def test_a_run_and_one_record_per_item_and_piece_and_a_second_time_adds_nothing(tc, legacy):
    before = legacy.state()
    sha, manifest = taken(legacy)
    got = post(tc, sha)
    assert got.status == 200, got.body
    out = got.json()
    want = len(manifest['items']) + sum(len(i.get('pieces', ())) for i in manifest['items'])
    assert (out['state'], out['records'], out['added'], out['already']) == (
        'SNAPSHOTTED', want, want, False)
    records = held(tc, entities.SourceRecord)
    assert len(records) == want == len(held(tc, entities.RunSource))
    (run,) = held(tc, entities.MigrationRun)
    assert (run.id, run.state, run.snapshot_id, run.manifest_sha, run.extracted_at) == (
        out['id'], 'SNAPSHOTTED', manifest['id'], sha, manifest['created_at'])
    kinds = sorted(r.record_kind for r in records if r.record_kind != 'file')
    assert kinds == ['entity', 'entity', 'lesson', 'relation', 'worklog-entry', 'worklog-entry']
    (plain,) = [r for r in records if r.record_kind == 'entity' and not r.record_key]
    assert plain.observed_at is None
    assert [x.at for x in held(tc, entities.RunSource) if x.source_id == plain.id] == ['entities[2]']
    (lesson,) = [r for r in records if r.record_kind == 'lesson']
    assert (lesson.record_key, lesson.observed_at, lesson.source_kind) == (
        'lesson:s:0', LESSON['created_at'], 'legacy')
    assert json.loads(store.get(lesson.blob)) == LESSON and lesson.sha256 == lesson.blob
    link = [x for x in held(tc, entities.RunSource) if x.source_id == lesson.id][0]
    assert link.at == 'entities[1]' and link.file_sha256 and link.mtime_ns
    stored = json.dumps([r.to_dict() for r in records])
    assert 'kept-private' not in stored and FAKE_KEY not in stored
    # events: counts, ids and states only
    said = events(tc)
    assert [t for t, _ in said][:2] == ['migration.created', 'migration.state_changed']
    assert said[-1][0] == 'migration.state_changed'
    text = ''.join(p for _, p in said)
    assert 'made' not in text and 'graph' not in text and not shows_home(legacy, text)

    again = post(tc, sha)
    assert again.status == 200, again.body
    assert again.json() == dict(out, added=0, already=True)
    # the same tree taken again is the same snapshot and the same run
    assert post(tc, taken(legacy)[0]).json()['already'] is True
    assert len(held(tc, entities.SourceRecord)) == want and events(tc) == said
    assert legacy.state() == before


def test_the_report_says_what_from_where_and_what_was_left_out(tc, legacy):
    sha, _m = taken(legacy)
    run = post(tc, sha).json()
    got = tc.http('GET', '/v1/migrations/%s' % run['id'])
    assert got.status == 200, got.body
    out = got.json()
    assert out['records'] == run['records'] and out['kinds']['lesson'] == 1
    # folders are shown as the inventory shows them: the home scrubbed
    shown = {r['path'] for r in _m['roots']}
    folders = {f['folder'] for f in out['folders']}
    assert folders and folders <= shown and not shows_home(legacy, json.dumps(out))
    why = {x['path']: x['reason'] for x in out['left_out']}
    assert why['.credentials.json'] == 'secret' and why['history.jsonl'] == 'category D'
    assert why['something-new.bin'] == 'unsupported'
    missing = tc.http('GET', '/v1/migrations/%s' % ids.new_id('migration_run'))
    assert missing.status == 404, missing.body


def test_two_snapshots_share_the_records_of_what_did_not_change(tc, legacy):
    first = post(tc, taken(legacy)[0]).json()
    write(os.path.join(legacy.projects[0], '.archeus', 'memory', 'worklog.json'),
          json.dumps([EPISODE, EPISODE, dict(EPISODE, title='another')]).encode())
    second = post(tc, taken(legacy)[0]).json()
    assert second['id'] != first['id'] and second['records'] == first['records'] + 1
    assert second['added'] == 2                 # the changed file and the new entry
    assert len(held(tc, entities.SourceRecord)) == first['records'] + 2
    assert len(held(tc, entities.RunSource)) == first['records'] + second['records']


def test_a_run_stopped_halfway_is_finished_by_running_it_again(tc, actor, legacy, monkeypatch):
    from archeus.core.application import legacy as history
    monkeypatch.setattr(history, 'BATCH', 7)
    sha, _m = taken(legacy)
    run, batches = history.prepare(sha, '0')
    write_ = tc.core.db.writer.execute
    write_(history.start_run, {'actor': actor, 'run': run})
    for batch in batches[:2]:
        write_(history.record_sources, {'actor': actor, 'run_id': run['id'], 'batch': batch})
    assert [r.state for r in held(tc, entities.MigrationRun)] == ['SNAPSHOTTING']
    assert len(held(tc, entities.RunSource)) == 14
    with pytest.raises(ValueError, match='14 of its'):
        write_(history.finish_run, {'actor': actor, 'run_id': run['id']})
    out = post(tc, sha).json()
    assert (out['state'], out['added'], out['already']) == ('SNAPSHOTTED', run['records'] - 14,
                                                            False)
    assert len(held(tc, entities.RunSource)) == run['records'] and len(batches) > 2
    assert max(json.loads(p)['linked'] for t, p in events(tc) if t == 'migration.recorded') == 7


@pytest.mark.parametrize('harm', ['missing', 'altered'])
@pytest.mark.parametrize('which', ['file', 'piece'])
def test_a_lost_copy_fails_the_run_before_anything_is_written(tc, legacy, harm, which):
    sha, manifest = taken(legacy)
    item = next(i for i in manifest['items'] if i.get('pieces'))
    blob = item['blob'] if which == 'file' else item['pieces'][-1]['blob']
    (path,) = [os.path.join(d, n) for d, _s, names in os.walk(store.root())
               for n in names if n == blob]
    if harm == 'missing':
        os.remove(path)
    else:
        os.chmod(path, 0o600)
        with open(path, 'ab') as f:
            f.write(b'x')
    got = post(tc, sha)
    assert (got.status, got.json()['error']) == (409, 'snapshot_damaged'), got.body
    assert not held(tc, entities.MigrationRun) and not held(tc, entities.SourceRecord)


def test_only_a_snapshot_of_the_store_is_read_and_no_records_from_the_request(tc, legacy):
    for said in ('0' * 64, '../x', store.put(b'{}')):
        got = post(tc, said)
        assert (got.status, got.json()['error']) == (404, 'snapshot_not_found'), got.body
    sha, _m = taken(legacy)
    got = tc.http('POST', '/v1/migrations', body={'snapshot': sha, 'records': [],
                                                  'idempotency_key': 'k'})
    assert got.status == 400, got.body


def test_a_paired_admin_device_neither_starts_nor_reads_a_run(tc, legacy):
    sha, _m = taken(legacy)
    run = post(tc, sha).json()
    device = _paired(tc)
    body = {'snapshot': sha, 'idempotency_key': ids.new_ulid()}
    for host in (TUNNEL, None):
        assert _as(tc, device, 'POST', '/v1/migrations', body, host=host).status == 403
        assert _as(tc, device, 'GET', '/v1/migrations/%s' % run['id'], host=host).status == 403
    assert len(held(tc, entities.MigrationRun)) == 1


def test_the_command_line_imports_and_reports(tc, legacy, capsys):
    sha, _m = taken(legacy)
    assert cli.main(['migrate', 'import', '--records-only', sha]) == 0
    said = capsys.readouterr().out
    run = said.split()[1].rstrip(':')
    assert ids.is_id(run, 'migration_run') and 'SNAPSHOTTED' in said and 'added' in said
    assert cli.main(['migrate', 'import', '--records-only', sha]) == 0
    assert 'nothing added' in capsys.readouterr().out
    assert cli.main(['migrate', 'report', run]) == 0
    said = capsys.readouterr().out
    assert 'lesson 1' in said and 'excluded: ' in said and not shows_home(legacy, said)
    assert cli.main(['migrate', 'import', sha]) == 2       # records-only is all there is yet


def test_a_version_20_database_keeps_its_data_and_gains_an_unpinned_column(tmp_path, actor):
    conn = _raw(tmp_path)
    migrate.migrate(conn, directory=_schema_at(tmp_path, 20))
    kid = ids.new_id('knowledge_item')
    body = json.dumps({'title': 'old', 'text': '', 'origin': 'explicit'})
    conn.execute('INSERT INTO knowledge_items (id, workspace_id, type, state, version, created_at, '
                 'updated_at, created_by, updated_by, body) VALUES (?, ?, ?, ?, 1, ?, ?, ?, ?, ?)',
                 (kid, ids.GLOBAL_WORKSPACE, 'LESSON', 'CONFIRMED', 't', 't', 'p', 'p', body))
    assert migrate.migrate(conn) == 21
    got = rows.get(conn, entities.KnowledgeItem, kid).entity
    assert got.title == 'old' and got.pinned is False
    conn.execute('UPDATE knowledge_items SET pinned = 1')
    assert rows.get(conn, entities.KnowledgeItem, kid).entity.pinned is True
    conn.close()


def test_a_pinned_item_does_not_decay(db, actor):
    def add(tx, *, actor, pinned):
        k = entities.KnowledgeItem(id=ids.new_id('knowledge_item'),
                                   workspace_id=ids.GLOBAL_WORKSPACE, type='LESSON',
                                   title='t %s' % pinned, state='CONFIRMED', pinned=pinned,
                                   origin='explicit')
        tx.insert(k, actor=actor)
        from archeus.core.domain.events import new_event
        from archeus.core.domain.values import Ref
        tx.append(new_event('knowledge_item.created', Ref('knowledge_item', k.id), actor))

        return {'id': k.id}

    made = {db.writer.execute(add, {'actor': actor, 'pinned': p})['id']: p for p in (True, False)}
    found = []
    with db.read() as conn:
        assemble._knowledge(conn, ids.GLOBAL_WORKSPACE, None, found, [])
    body = assemble.select({'candidates': found, 'query': 't', 'as_of_at': '2099-01-01T00:00:00Z',
                            'workspace_id': ids.GLOBAL_WORKSPACE, 'project_id': None,
                            'as_of_seq': 0, 'excluded': [], 'missing_information': []})
    rec = {made[i['ref']['id']]: i['signals']['rec'] for i in body['items']}
    assert rec == {True: 1.0, False: 0.0}


def test_the_report_names_what_the_snapshot_could_not_tell(tc, legacy, capsys):
    write(os.path.join(legacy.home, '.claude', 'archeus.json'), b'{"accounts": [')
    sha, manifest = taken(legacy)
    assert manifest['notes']
    run = post(tc, sha).json()['id']
    out = tc.http('GET', '/v1/migrations/%s' % run).json()
    assert out['notes'] == manifest['notes']
    # the second project's graph does not parse
    assert ('.archeus/memory/graph.json', 'corrupt') in [(u['path'], u['parsed'])
                                                       for u in out['unread']]
    assert cli.main(['migrate', 'report', run]) == 0
    said = capsys.readouterr().out
    assert 'note: ' + manifest['notes'][0] in said and 'no single record' in said
    (path,) = [os.path.join(d, n) for d, _s, names in os.walk(store.root())
               for n in names if n == sha]
    write(path, b'altered')
    assert tc.http('GET', '/v1/migrations/%s' % run).json()['notes'] is None
    os.remove(path)
    assert tc.http('GET', '/v1/migrations/%s' % run).json()['notes'] is None
    assert cli.main(['migrate', 'report', run]) == 0
    assert 'manifest is gone' in capsys.readouterr().out


def test_refusals_are_said_in_words(tc, legacy, capsys):
    assert cli.main(['migrate', 'import', '--records-only', '0' * 64]) == 2
    said = capsys.readouterr().err
    assert 'no snapshot with that id' in said and 'snapshot_not_found' not in said
    sha, manifest = taken(legacy)
    blob = next(i['blob'] for i in manifest['items'] if 'blob' in i)
    (path,) = [os.path.join(d, n) for d, _s, names in os.walk(store.root())
               for n in names if n == blob]
    os.remove(path)
    assert cli.main(['migrate', 'import', '--records-only', sha]) == 2
    said = capsys.readouterr().err
    assert 'cannot be used' in said and 'missing or altered' in said
    assert 'Nothing was recorded' not in said      # a run begun earlier may hold some
    assert cli.main(['migrate', 'report', ids.new_id('migration_run')]) == 2
    assert 'no migration run' in capsys.readouterr().err


def test_an_answer_that_does_not_come_says_to_run_it_again(tc, legacy, capsys, monkeypatch):
    from archeus.cli.tui import client
    from archeus.core.application import legacy as history
    real = history.record_sources

    def record_sources(tx, **kw):
        time.sleep(1.5)
        return real(tx, **kw)

    monkeypatch.setattr(history, 'record_sources', record_sources)
    monkeypatch.setattr(client, 'IMPORT_TIMEOUT_S', 1, raising=False)
    sha, _m = taken(legacy)
    assert cli.main(['migrate', 'import', '--records-only', sha]) == 2
    said = capsys.readouterr().err
    assert 'Run the same command again' in said and 'archeus status' not in said
    deadline = time.monotonic() + 30
    while [r.state for r in held(tc, entities.MigrationRun)] != ['SNAPSHOTTED']:
        assert time.monotonic() < deadline
        time.sleep(0.1)


def test_a_report_is_waited_for_as_long_as_the_recording(monkeypatch):
    from archeus.cli.tui import client
    waits = []

    def _open(self, method, path, **kw):
        waits.append(kw['timeout'])
        raise client.CoreError(0, 'network', {})

    monkeypatch.setattr(client.Core, '_open', _open)
    core = client.Core(1, 'made-up')
    for path in ('/v1/migrations/' + ids.new_id('migration_run'), '/v1/sync'):
        with pytest.raises(client.CoreError):
            core.get(path)
    assert waits == [client.IMPORT_TIMEOUT_S, client.TIMEOUT_S]


def test_an_error_of_ours_while_reading_a_snapshot_is_in_the_log(tc, legacy, monkeypatch, caplog):
    from archeus.core.application import legacy as history

    def build(manifest):
        raise TypeError('a mistake in this code')

    monkeypatch.setattr(history.records, 'build', build)
    got = post(tc, taken(legacy)[0])
    assert (got.status, got.json()['error']) == (409, 'snapshot_damaged'), got.body
    assert 'a mistake in this code' in caplog.text


def test_recording_waits_longer_than_other_commands():
    from archeus.cli.tui import client
    assert client.IMPORT_TIMEOUT_S >= 600 > client.TIMEOUT_S


@pytest.mark.parametrize('handler', [routes.import_records, routes.migration_report])
def test_the_migration_routes_are_this_computers_only(handler):
    """The handler's own check, asked directly: the layers above it refuse a paired
    device too, so only this goes red when it is taken off."""
    from types import SimpleNamespace
    req = SimpleNamespace(peer=('192.0.2.1', 1), headers={'Host': '127.0.0.1'}, params={'id': 'x'},
                          body={'snapshot': '0' * 64},
                          api=SimpleNamespace(origin=SimpleNamespace(local_host=lambda h: True)))
    with pytest.raises(routes.Refused) as no:
        handler(req)
    assert no.value.code == 'host_not_allowed'


def test_each_migrate_command_has_its_own_description():
    lines = cli.USAGE.splitlines()
    under = {line.split('migrate ')[1].split()[0]: lines[n + 1].strip()
             for n, line in enumerate(lines) if 'archeus migrate ' in line
             and n + 1 < len(lines)}
    assert under['diff'].startswith('what two snapshots hold')
    assert under['import'].startswith('have Core record')


def forged(manifest, change):
    """The manifest changed by hand and stored again, its id made to fit."""
    m = json.loads(json.dumps(manifest))
    change(m)
    m['id'] = snapshot._identity(m)
    return store.put(json.dumps(m).encode())


def _late_value(m):
    m['items'][-1]['store'] = 7


def _unknown_root(m):
    m['items'][-1]['root'] = 'nowhere'


def _no_key(m):
    del m['items'][-1]['classification']


def _other_piece(m):
    item = next(i for i in m['items'] if i.get('pieces'))
    item['pieces'][-1]['blob'] = store.put(b'{"id": "not the one"}')


@pytest.mark.parametrize('change', [_late_value, _unknown_root, _no_key, _other_piece])
def test_a_hand_made_manifest_is_refused_before_anything_is_written(tc, legacy, change,
                                                                    monkeypatch):
    from archeus.core.application import legacy as history
    monkeypatch.setattr(history, 'BATCH', 7)
    _sha, manifest = taken(legacy)
    got = post(tc, forged(manifest, change))
    assert (got.status, got.json()['error']) == (409, 'snapshot_damaged'), got.body
    assert not held(tc, entities.MigrationRun) and not held(tc, entities.SourceRecord)
