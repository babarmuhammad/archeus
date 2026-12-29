"""`archeus migrate dry-run` (P22-H step H4): the import into a database of its own, and a
report. Made-up homes and made-up keys only."""

import hashlib
import json
import os
import sqlite3
import subprocess
import sys

import pytest

from archeus.cli import main as cli
from archeus.core.application import legacy as history
from archeus.infra import paths
from archeus.infra.artifacts import store
from archeus.infra.db import Database, connection
from archeus.legacy import dryrun
from v1.integration.test_legacy_records import (  # noqa: F401  (legacy is a fixture)
    GRAPH, forged, legacy, post, taken)
from v1.legacy_home import FAKE_KEY, write


@pytest.fixture(autouse=True)
def claude_dir(tmp_path, monkeypatch):
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude-config'))


def dry_run(sha, capsys, code=0):
    """(the report's address, the report, what was said)."""
    assert cli.main(['migrate', 'dry-run', sha]) == code
    said = capsys.readouterr().out
    at = said.split()[2].rstrip(':')
    return at, json.loads(store.get(at)), said


def scratch():
    place = os.path.join(paths.archeus_home(), 'dryrun')
    return os.listdir(place) if os.path.isdir(place) else []


def files(folder):
    """Every name under *folder*, with size, mtime and hash."""
    out = {}
    for at, _dirs, names in os.walk(folder):
        for name in names:
            path = os.path.join(at, name)
            st = os.stat(path)
            with open(path, 'rb') as f:
                out[os.path.relpath(path, folder)] = (st.st_size, st.st_mtime_ns,
                                                      hashlib.sha256(f.read()).hexdigest())
    return out


def live_files():
    """The live database, its side files and its backups."""
    return {name: v for name, v in files(str(paths.archeus_home())).items()
            if name.startswith(('archeus.db', 'backups'))}


def test_with_core_stopped_not_a_byte_of_the_live_database_changes(legacy, capsys):
    Database.open().close()
    holder = connection.connect(connection.db_path())      # keeps -wal and -shm there
    try:
        holder.execute('CREATE TABLE made_up (x)')
        holder.execute('INSERT INTO made_up VALUES (1)')
        sha, _m = taken(legacy)
        before, home = live_files(), legacy.state()
        assert {'archeus.db', 'archeus.db-wal', 'archeus.db-shm'} <= set(before)
        at, report, _said = dry_run(sha, capsys)
        assert report['records'] > 0 and scratch() == []
        assert live_files() == before and legacy.state() == home
    finally:
        holder.close()


def test_with_no_live_database_none_is_made(legacy, capsys):
    dry_run(taken(legacy)[0], capsys)
    assert not os.path.exists(connection.db_path())


def held(tc):
    with tc.core.db.read() as conn:
        names = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")]
        return {n: [tuple(r) for r in conn.execute('SELECT * FROM "%s"' % n)] for n in names}


@pytest.mark.core
def test_with_core_running_no_row_and_no_event_is_added(tc, legacy, capsys):
    sha, _m = taken(legacy)
    before = held(tc)
    _at, report, _said = dry_run(sha, capsys)
    assert held(tc) == before and report['records'] > 0 and scratch() == []


def test_the_report_says_what_would_be_recorded_left_out_and_judged(legacy, capsys):
    sha, manifest = taken(legacy)
    at, report, said = dry_run(sha, capsys)
    want = len(manifest['items']) + sum(len(i.get('pieces', ())) for i in manifest['items'])
    assert (report['snapshot_id'], report['transform'], report['records']) == (
        manifest['id'], 'record.v1', want)
    assert report['tool_version'] and report['kinds']['lesson'] == 1
    assert sum(s['found'] for s in report['sources']) == want
    assert sum(sum(s['classes'].values()) for s in report['sources']) == want
    for s in report['sources']:
        assert s['recorded'] == s['found'] and s['mapped'] is None
        assert 0 <= s['bytes_kept'] <= s['bytes_found']
    why = {x['path']: x['reason'] for x in report['left_out']}
    assert why['.credentials.json'] == 'secret' and why['history.jsonl'] == 'category D'
    assert report['unread'] and report['notes'] == manifest['notes']
    secrets = report['secrets']
    assert secrets['never_opened'] == sum(i['category'] == 'C' for i in manifest['items'])
    assert secrets['redacted_places'] == sum(len(i.get('redacted', ())) for i in manifest['items'])
    assert secrets['redacted_places'] > 0
    gates = {g['gate']: (g['result'], g['step']) for g in report['gates']}
    # the sources are not compared with the manifest here, so nothing says `accounted`
    assert gates == {name: ('not checked', step) for name, step in (
        ('accounted', 'H13'), ('classified', 'H13'), ('silent losses', 'H13'), ('conflicts', 'H8'),
        ('provenance', 'H13'), ('project files', 'cutover preparation'), ('rollback', 'H6'),
        ('determinism', 'H13'), ('readable', 'H13'), ('recoverable', 'H13'))}
    assert report['answer'] == 'incomplete'
    assert 'no checked gate failed, 10 not checked' in said
    assert 'every entry of the snapshot’s manifest was recorded' in said
    text = store.get(at).decode('ascii')
    for private in (FAKE_KEY, 'kept-private', GRAPH['entities'][1]['summary'], 'dryrun'):
        assert private not in text
    # folders as the snapshot shows them: the home scrubbed, Archeus's own place nowhere
    assert {s['folder'] for s in report['sources']} == {r['path'] for r in manifest['roots']}
    for root in (legacy.home, str(paths.archeus_home())):
        assert not any(h in text + said for h in (root, root.replace('\\', '/'),
                                                  root.replace('\\', '\\\\')))
    # read back by the same command as an inventory or a snapshot
    assert cli.main(['migrate', 'report', at]) == 0
    again, first = capsys.readouterr().out.splitlines(), said.splitlines()
    assert first[0] == 'dry run %s: %s' % (at, again[0]) and first[1:] == again[1:]


def test_the_same_snapshot_twice_gives_the_same_bytes(legacy, capsys):
    sha, _m = taken(legacy)
    assert dry_run(sha, capsys)[0] == dry_run(sha, capsys)[0]
    # taken again from the same tree: another time, the same report
    assert dry_run(taken(legacy)[0], capsys)[0] == dry_run(sha, capsys)[0]


def test_an_exclusion_without_a_reason_fails_the_dry_run(legacy, capsys):
    def change(m):
        del next(i for i in m['items'] if i['classification'] == 'excluded')['reason']

    _at, report, said = dry_run(forged(taken(legacy)[1], change), capsys, code=1)
    assert report['answer'] == 'failed' and 'failed' in said
    assert {g['gate']: g['result'] for g in report['gates']}['classified'] == 'failed'


def test_an_entry_of_the_manifest_that_was_not_recorded_fails_the_dry_run(legacy, capsys,
                                                                         monkeypatch):
    real = history.report

    def one_short(conn, run_id):
        held = real(conn, run_id)
        counts = held['folders'][0]['counts']
        counts[next(iter(counts))] -= 1
        return held

    monkeypatch.setattr(history, 'report', one_short)
    _at, report, said = dry_run(taken(legacy)[0], capsys, code=1)
    assert report['answer'] == 'failed' and 'was recorded' not in said
    assert {g['gate']: g['result'] for g in report['gates']}['accounted'] == 'failed'


@pytest.mark.core
def test_the_import_and_the_dry_run_go_through_one_function(tc, legacy, capsys, monkeypatch):
    real, calls = history.record, []

    def record(run_command, run, batches):
        calls.append(run['id'])
        return real(run_command, run, batches)

    monkeypatch.setattr(history, 'record', record)
    sha, _m = taken(legacy)
    dry_run(sha, capsys)
    assert post(tc, sha).status == 200
    assert len(calls) == 2 and calls[0] == calls[1]


def test_no_snapshot_and_a_damaged_one_are_refused_in_the_words_of_import(legacy, capsys):
    assert cli.main(['migrate', 'dry-run', '0' * 64]) == 2
    assert 'There is no snapshot with that id' in capsys.readouterr().err
    sha, manifest = taken(legacy)
    blob = next(i['blob'] for i in manifest['items'] if 'blob' in i)
    (path,) = [os.path.join(d, n) for d, _s, names in os.walk(store.root())
               for n in names if n == blob]
    os.remove(path)
    assert cli.main(['migrate', 'dry-run', sha]) == 2
    said = capsys.readouterr()
    assert 'This snapshot cannot be used' in said.err and 'missing or altered' in said.err
    assert not said.out and scratch() == []


@pytest.mark.parametrize('where', ['home', 'inside-project', 'inside-claude', 'archeus', 'db'])
def test_a_scratch_place_in_a_source_or_at_the_live_database_is_refused(legacy, where):
    from archeus.legacy import dryrun, inventory
    Database.open().close()
    sha, _m = taken(legacy)
    place = {'home': legacy.home,
             'inside-project': os.path.join(legacy.projects[0], '.archeus'),
             'inside-claude': os.path.join(legacy.home, '.claude'),
             'archeus': str(paths.archeus_home()), 'db': connection.db_path()}[where]
    before, live = legacy.state(), live_files()
    with pytest.raises(inventory.Refused, match='scratch'):
        dryrun.run(sha, '0', place)
    assert legacy.state() == before and live_files() == live


@pytest.mark.parametrize('error,words', [
    (OSError(28, 'No space left on device'), 'not enough free disk space'),
    (sqlite3.OperationalError('database or disk is full'), 'not enough free disk space'),
    (sqlite3.OperationalError('disk I/O error'), 'could not write its scratch database')])
def test_a_run_that_fails_leaves_nothing_and_says_why(legacy, capsys, monkeypatch, error, words):
    def record_sources(tx, **kw):
        raise error

    sha, _m = taken(legacy)
    kept = files(store.root())
    monkeypatch.setattr(history, 'record_sources', record_sources)
    assert cli.main(['migrate', 'dry-run', sha]) == 1
    said = capsys.readouterr()
    assert words in said.err and not said.out and 'Traceback' not in said.err
    assert scratch() == [] and files(store.root()) == kept


KILLED = '''
import os, sys
from archeus.core.application import legacy as history
from archeus.legacy import dryrun
history.record_sources = lambda tx, **kw: os._exit(7)
dryrun.run(sys.argv[1], '0')
'''


def test_the_next_dry_run_removes_what_a_killed_one_left_and_nothing_else(legacy, capsys):
    from archeus.legacy import dryrun
    sha, _m = taken(legacy)
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(sys.path))
    assert subprocess.run([sys.executable, '-c', KILLED, sha], env=env, timeout=120).returncode == 7
    (left,) = scratch()
    place = os.path.join(paths.archeus_home(), 'dryrun')
    # not provably a dry run's: no mark of one
    write(os.path.join(place, 'archeus-dryrun-other', 'kept.txt'), b'made up')
    write(os.path.join(place, 'another', 'owner'), b'')
    write(os.path.join(place, 'another', 'lock'), b'')
    # one that is still running holds its lock
    with dryrun._scratch(place) as running:
        write(os.path.join(running, 'a.db'), b'made up')
        dry_run(sha, capsys)
        assert sorted(scratch()) == sorted(['archeus-dryrun-other', 'another',
                                            os.path.basename(running)])
        assert {'a.db', 'lock', 'owner'} <= set(os.listdir(running))
    assert left not in scratch()


def test_the_command_is_described():
    assert 'archeus migrate dry-run <snapshot>' in cli.USAGE


def test_the_command_imports_no_old_loader(legacy, tmp_path):
    """Importing the old config reads the real home and may move a file there."""
    sha, _m = taken(legacy)
    decoy = tmp_path / 'decoy'
    write(str(decoy / '.claude' / 'archeus.json'), b'{not json')
    env = dict(os.environ, HOME=str(decoy), USERPROFILE=str(decoy),
               CLAUDE_CONFIG_DIR=str(decoy / '.claude'))
    code = ('import sys\n'
            'from claude_sessions.cli import dispatch\n'
            'try:\n'
            '    dispatch(["archeus", "migrate", "dry-run", sys.argv[1]])\n'
            'except SystemExit as e:\n'
            '    assert e.code == 0, e.code\n'
            'bad = [m for m in sys.modules if m.split(".")[0] == "claude_sessions"\n'
            '       and m not in ("claude_sessions", "claude_sessions.cli")]\n'
            'assert not bad, bad\n')
    r = subprocess.run([sys.executable, '-c', code, sha], env=env, capture_output=True,
                       text=True, timeout=120,
                       cwd=os.path.dirname(os.path.dirname(os.path.dirname(cli.__file__))))
    assert r.returncode == 0, r.stderr
    assert os.listdir(str(decoy / '.claude')) == ['archeus.json']


def test_a_scratch_place_that_is_not_local_is_said_as_that(legacy, capsys, monkeypatch):
    from archeus.legacy import inventory
    sha, _m = taken(legacy)

    def refuse(path):
        raise inventory.Refused('a network or device path is not inventoried')

    monkeypatch.setattr(inventory, '_local', refuse)
    assert cli.main(['migrate', 'dry-run', sha]) == 2
    said = capsys.readouterr().err
    assert 'nothing was run' in said and 'no snapshot' not in said


def test_a_scratch_folder_that_stays_is_said_and_the_next_dry_run_removes_it(legacy, capsys,
                                                                            monkeypatch):
    real = os.remove

    def held_open(path, *a, **kw):
        if os.path.basename(path) == 'archeus.db' and 'archeus-dryrun-' in path:
            raise PermissionError(13, 'made up')
        real(path, *a, **kw)

    sha, _m = taken(legacy)
    monkeypatch.setattr(os, 'remove', held_open)
    assert cli.main(['migrate', 'dry-run', sha]) == 0
    said = capsys.readouterr().err
    (left,) = scratch()
    assert 'is still there' in said and left in said and str(paths.archeus_home()) not in said
    monkeypatch.setattr(os, 'remove', real)
    dry_run(sha, capsys)
    assert scratch() == []


def test_a_source_folder_that_now_leads_to_a_network_is_said_as_that(legacy, capsys,
                                                                     monkeypatch):
    from archeus.legacy import inventory
    sha, manifest = taken(legacy)
    folders, real = {r['at'] for r in manifest['roots']}, inventory._local

    def local(path):
        if path in folders:
            raise inventory.Refused('a network or device path is not inventoried')
        return real(path)

    monkeypatch.setattr(inventory, '_local', local)
    assert cli.main(['migrate', 'dry-run', sha]) == 2
    said = capsys.readouterr().err
    assert 'source folder' in said and 'nothing was run' in said and 'no snapshot' not in said


def test_a_manifest_no_snapshot_writes_is_refused_without_a_traceback(legacy):
    """In a process of its own: the test runner takes the log records otherwise."""
    def change(m):
        del m['items'][-1]['classification']

    sha = forged(taken(legacy)[1], change)
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(sys.path), PYTHONIOENCODING='utf-8')
    r = subprocess.run([sys.executable, '-c',
                        'import sys\nfrom archeus.cli.main import main\n'
                        'raise SystemExit(main(["migrate", "dry-run", sys.argv[1]]))', sha],
                       env=env, capture_output=True, encoding='utf-8', timeout=120)
    assert r.returncode == 2, r.stderr
    assert 'This snapshot cannot be used' in r.stderr and len(r.stderr.splitlines()) == 1, r.stderr


def test_a_folder_another_dry_run_is_sweeping_is_not_said_to_stay(tmp_path, capsys, monkeypatch):
    folder = tmp_path / 'left'
    folder.mkdir()
    (folder / 'owner').write_bytes(b'')
    real = os.remove

    def first_there(path):
        real(path)
        real(path)
    monkeypatch.setattr(dryrun.os, 'remove', first_there)
    dryrun._remove(str(folder))
    assert capsys.readouterr().err == ''
