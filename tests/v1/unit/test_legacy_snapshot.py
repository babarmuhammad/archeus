"""`archeus migrate snapshot` (P22-H step H2): what must not be lost, copied once,
exactly, without the secrets. Made-up homes and made-up keys only."""

import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import sys

import pytest

from archeus.cli import main as cli
from archeus.infra.artifacts import store
from archeus.legacy import inventory, secrets, snapshot
from v1.legacy_home import FAKE_KEY, HOME_FILES, LegacyHome, write
from v1.unit.test_legacy_inventory import link
from v1.unit.test_legacy_secrets import BEARER, PEM, PLAIN, TOKEN

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
#: the settings under the app's earlier name, which only the fixture may spell
OLD = next(n for n in HOME_FILES if n.startswith('.claude/claude') and n.endswith('.json'))


@pytest.fixture
def legacy():
    return LegacyHome()


def args(legacy, what='snapshot'):
    out = ['migrate', what, '--home', legacy.home]
    for p in legacy.projects:
        out += ['--project', p]
    return out


def take(legacy, capsys):
    """(the sha the command printed, the manifest, what it said, stderr included)"""
    assert cli.main(args(legacy)) == 0
    got = capsys.readouterr()
    said = got.out + got.err
    sha = said.split()[1]
    return sha, json.loads(store.get(sha)), said


def items(manifest):
    """{the file's own path: its item}"""
    roots = {r['id']: r['at'] for r in manifest['roots']}
    return {os.path.normpath(os.path.join(roots[i['root']], i['path'])): i
            for i in manifest['items']}


def read(path):
    with open(path, 'rb') as f:
        return f.read()


def at(legacy, *parts, project=None):
    return os.path.normpath(os.path.join(legacy.home if project is None
                                         else legacy.projects[project], *parts))


def graph_of(legacy, project=0):
    return at(legacy, '.archeus', 'memory', 'graph.json', project=project)


def stored_snapshots():
    found = []
    for folder, _dirs, files in os.walk(store.root()):
        for name in files:
            data = read(os.path.join(folder, name))
            if data.startswith(b'{') and b'"%s"' % snapshot.KIND.encode() in data:
                found.append(name)
    return found


def test_a_and_b_are_copied_byte_for_byte_d_is_hashed_and_c_is_only_named(legacy, capsys):
    before = legacy.state()
    _sha, m, said = take(legacy, capsys)
    assert legacy.state() == before
    seen = set()
    for path, item in items(m).items():
        cat, cls = item['category'], item['classification']
        seen.add((cat, cls))
        if cat in ('A', 'B') and cls == 'copied':
            assert store.get(item['blob']) == read(path), path
            assert (item['sha256'], item['size']) == (item['blob'], len(read(path)))
        else:
            assert 'blob' not in item or cls == 'redacted', path
        if cat in ('C', None):
            assert cls == 'excluded' and 'sha256' not in item, path
        if cat == 'C':
            assert not {'size', 'mtime_ns'} & set(item), path
        if cat == 'D':
            assert cls == 'reference-only', path
    assert {('A', 'copied'), ('B', 'copied'), ('D', 'reference-only'), ('C', 'excluded')} <= seen
    assert {i['classification'] for i in m['items'] if i['store'] == 'settings'} == {
        'redacted', 'reference-only'}                      # one parses, the made-up one does not
    assert said.splitlines()[1].startswith('id %s' % m['id'])


def test_no_login_file_and_no_unknown_file_is_opened(legacy, capsys):
    opened, watching = [], [True]
    sys.addaudithook(lambda event, a: watching[0] and event == 'open'
                     and isinstance(a[0], str) and opened.append(a[0]))
    real = inventory._open_read
    try:
        inventory._open_read = lambda p: opened.append(p) or real(p)
        assert cli.main(args(legacy)) == 0
    finally:
        inventory._open_read, watching[0] = real, False
    assert any(p.endswith('graph.json') for p in opened)
    assert not {os.path.basename(p) for p in opened} & {
        '.credentials.json', 'auth.json', 'work.json', '.claude.json', 'something-new.bin'}


def plant(legacy):
    """A key of each kind in every sort of file the snapshot reads."""
    j = json.dumps
    legacy.settings({'accounts': [{'name': 'work', 'dir': at(legacy, 'work-account')}],
                     'provider_api_key': FAKE_KEY, 'otel_headers': 'h=' + PLAIN,
                     'providers': [{'id': 'p', 'api_key': PLAIN,
                                    'gateway_target_api_key': PLAIN}]})
    write(at(legacy, *OLD.split('/')), j({'omniroute_api_key': PLAIN}).encode())
    write(at(legacy, '.claude', 'archeus.json.corrupt-20260101'), j({'api_key': PLAIN}).encode())
    write(at(legacy, '.claude', '.credentials.json'), TOKEN.encode())
    write(graph_of(legacy), j({'entities': [{'type': 'lesson', 'name': TOKEN, 'pem': PEM}],
                               'relations': [['a', 'b', BEARER]]}).encode())
    write(graph_of(legacy, 1), ('{"entities": [ "%s"' % TOKEN).encode())      # corrupt
    write(at(legacy, '.archeus', 'memory', 'worklog.json', project=0),
          ('[{"note": "\\u0067hp_%s"}, {"note": "%s\\n%s"}]'
           % (TOKEN[4:], TOKEN[:12], TOKEN[12:])).encode())
    write(at(legacy, '.archeus', 'plan-latest.md', project=0),
          ('# plan\n%s\n%s\n%s\n' % (TOKEN[:12], TOKEN[12:], PEM)).encode())
    write(at(legacy, '.archeus', 'session-log.md', project=0),
          ('Authorization: %s\npassword=%s\n' % (BEARER, PLAIN)).encode())
    write(at(legacy, 'CLAUDE.md', project=0),
          ('<!-- ARCHEUS:KEEP -->\ntoken: %s\n' % TOKEN).encode())
    write(at(legacy, '.archeus', 'bash-log.txt', project=0), TOKEN.encode())


def test_no_planted_key_is_in_any_blob_manifest_output_or_log(legacy, capsys, caplog,
                                                             archeus_home):
    caplog.set_level(logging.DEBUG)
    plant(legacy)
    before = legacy.state()
    sha, m, said = take(legacy, capsys)
    assert cli.main(['migrate', 'report', sha]) == 0
    out = capsys.readouterr()
    everything = said + out.out + out.err + caplog.text
    for folder, _dirs, files in os.walk(str(archeus_home)):
        everything += ''.join(read(os.path.join(folder, n)).decode('utf-8', 'replace')
                              for n in files)
    for piece in (TOKEN[:12], TOKEN[12:], TOKEN[4:], PLAIN, FAKE_KEY, BEARER.split()[1],
                  'FAKEFAKE'):
        assert piece not in everything, piece
    by = items(m)
    changed = {p for p, i in by.items() if i['classification'] == 'redacted'}
    assert changed == {
        at(legacy, '.claude', 'archeus.json'), at(legacy, *OLD.split('/')),
        graph_of(legacy), graph_of(legacy, 1),
        at(legacy, '.archeus', 'memory', 'worklog.json', project=0),
        at(legacy, '.archeus', 'plan-latest.md', project=0),
        at(legacy, '.archeus', 'session-log.md', project=0),
        at(legacy, 'CLAUDE.md', project=0)}
    for p in changed:            # nothing a secret's value or length could be read off
        assert by[p]['redacted'] and not {'sha256', 'size', 'offset'} & set(by[p]), p
    assert by[at(legacy, '.claude', 'archeus.json')]['redacted'][0] == {
        'field': 'provider_api_key'}
    assert 'providers[0].api_key' in out.out
    assert legacy.state() == before


def test_each_record_of_the_graph_and_worklog_is_kept_as_its_own_bytes(legacy, capsys):
    one, two = '{ "name":"a",  "type":"module"}', '{"type":"lesson","n":1.50}'
    write(graph_of(legacy), ('{"schema_version":3,"entities":[%s, %s],"relations":[]}'
                             % (one, two)).encode())
    write(graph_of(legacy, 1), b'{"schema_version": 9, "entities": []}')
    _sha, m, _said = take(legacy, capsys)
    by = items(m)
    got = [(p['kind'], p['at'], store.get(p['blob'])) for p in by[graph_of(legacy)]['pieces']]
    assert got == [('entity', 'entities[0]', one.encode()),
                   ('lesson', 'entities[1]', two.encode())]
    newer = by[graph_of(legacy, 1)]
    assert (newer['parsed'], newer.get('pieces')) == ('newer', None)
    assert store.get(newer['blob']) == read(graph_of(legacy, 1))


def test_a_corrupt_graph_is_kept_whole_and_marked(legacy, capsys):
    item = items(take(legacy, capsys)[1])[graph_of(legacy, 1)]
    assert (item['classification'], item['parsed']) == ('copied', 'corrupt')
    assert store.get(item['blob']) == b'{"entities": ['


def test_the_same_file_under_two_accounts_is_two_records_and_one_blob(legacy, capsys):
    write(at(legacy, 'work-account', 'archeus-loops.json'), b'{}')
    write(at(legacy, '.claude', 'archeus-loops.json'), b'{}')
    found = [i for i in take(legacy, capsys)[1]['items'] if i['store'] == 'loops']
    assert len(found) == 2 and len({i['blob'] for i in found}) == 1


def between_the_reads(monkeypatch, path, change):
    """Run *change* after the snapshot's first read of *path*, before its second."""
    real = snapshot._once

    def once(p, upto):
        got = real(p, upto)
        if os.path.normpath(p) == path and upto is None:     # only a first read has no limit
            change()
        return got
    monkeypatch.setattr(snapshot, '_once', once)


def test_a_file_changed_between_the_two_reads_is_said_and_not_copied(legacy, capsys, monkeypatch):
    plan = at(legacy, '.archeus', 'plan-latest.md', project=0)
    real, count = snapshot._once, []

    def once(p, upto):
        got = real(p, upto)
        if os.path.normpath(p) == plan and upto is None:       # after every first read
            count.append(p)
            write(plan, b'rewritten %d\n' % len(count) * len(count))
        return got
    monkeypatch.setattr(snapshot, '_once', once)
    _sha, m, said = take(legacy, capsys)
    item = items(m)[plan]
    assert (item['status'], item['classification']) == ('changed-during-snapshot', 'excluded')
    assert 'blob' not in item and 'sha256' not in item
    assert 'changed-during-snapshot' in said and 'plan-latest.md' in said
    assert items(m)[graph_of(legacy)]['classification'] == 'copied'


def test_a_change_of_the_same_size_and_time_is_seen_by_its_hash(legacy, capsys, monkeypatch):
    plan = at(legacy, '.archeus', 'plan-latest.md', project=0)
    write(plan, b'aaaa')
    stamp = os.stat(plan).st_mtime_ns
    real, count = snapshot._once, []

    def once(p, upto):
        got = real(p, upto)
        if os.path.normpath(p) == plan and upto is None:
            count.append(p)
            with open(plan, 'r+b') as f:
                f.write(b'%04d' % len(count))
            os.utime(plan, ns=(stamp, stamp))
        return got
    monkeypatch.setattr(snapshot, '_once', once)
    assert items(take(legacy, capsys)[1])[plan]['status'] == 'changed-during-snapshot'


def test_a_log_that_grows_is_copied_up_to_a_recorded_offset(legacy, capsys, monkeypatch):
    log = at(legacy, '.archeus', 'session-log.md', project=0)
    write(log, b'one\ntwo\n')

    def grow():
        with open(log, 'ab') as f:
            f.write(b'three\n')
    between_the_reads(monkeypatch, log, grow)
    item = items(take(legacy, capsys)[1])[log]
    assert (item['classification'], item['offset']) == ('copied', 8)
    assert store.get(item['blob']) == b'one\ntwo\n'


def test_a_log_caught_mid_line_stops_at_the_last_whole_line(legacy, capsys, monkeypatch):
    log = at(legacy, '.archeus', 'session-log.md', project=0)
    write(log, b'one\ntw')

    def grow():
        with open(log, 'ab') as f:
            f.write(b'o\n')
    between_the_reads(monkeypatch, log, grow)
    item = items(take(legacy, capsys)[1])[log]
    assert (item['offset'], store.get(item['blob'])) == (4, b'one\n')


def test_a_run_that_stops_half_way_leaves_no_snapshot(legacy, capsys, monkeypatch):
    real, calls = store.put, []

    def put(data, home=None):
        calls.append(data)
        if len(calls) == 5:
            raise OSError('disk full')
        return real(data, home)
    monkeypatch.setattr(store, 'put', put)
    assert cli.main(args(legacy)) == 1
    out = capsys.readouterr()
    assert 'no snapshot' in out.err and not out.out
    assert stored_snapshots() == []


def test_a_blob_that_does_not_read_back_leaves_no_snapshot(legacy, capsys, monkeypatch):
    real = store.put

    def put(data, home=None):
        sha = real(data, home)
        if data.startswith(b'made up:'):
            with open(store.path_for(sha, home), 'ab') as f:
                f.write(b'rot')
        return sha
    monkeypatch.setattr(store, 'put', put)
    assert cli.main(args(legacy)) == 1
    assert 'read back' in capsys.readouterr().err
    assert stored_snapshots() == []


def test_a_file_over_the_copy_limit_is_referenced_only(legacy, capsys, monkeypatch):
    plan = at(legacy, '.archeus', 'plan-latest.md', project=0)
    write(plan, b'x' * 2000)
    monkeypatch.setattr(snapshot, 'COPY_MAX', 1000)
    item = items(take(legacy, capsys)[1])[plan]
    assert (item['classification'], item['size'], len(item['sha256'])) == ('reference-only', 2000, 64)
    assert 'blob' not in item and 'limit' in item['reason']


def test_the_same_tree_gives_the_same_snapshot_apart_from_the_time(legacy, capsys):
    a_sha, a, _ = take(legacy, capsys)
    b_sha, b, _ = take(legacy, capsys)
    assert a.pop('created_at') <= b.pop('created_at')
    assert a == b
    assert snapshot.load(a_sha)['id'] == a['id']


def test_a_path_longer_than_260_characters_is_copied(legacy, capsys):
    name = os.path.join(legacy.projects[0], 'notes', *['d' * 60] * 5, 'far.md')
    long = '\\\\?\\' + name if os.name == 'nt' else name
    os.makedirs(os.path.dirname(long))
    with open(long, 'wb') as f:
        f.write(b'far')
    try:
        assert len(name) > 260
        item = items(take(legacy, capsys)[1])[os.path.normpath(name)]
        assert store.get(item['blob']) == b'far'
    finally:
        shutil.rmtree(('\\\\?\\' if os.name == 'nt' else '')
                      + os.path.join(legacy.projects[0], 'notes'))


def test_report_reads_a_snapshot_and_shows_no_home_path(legacy, capsys):
    sha, _m, said = take(legacy, capsys)
    assert cli.main(['migrate', 'report', sha]) == 0
    out = capsys.readouterr().out
    assert 'memory-graph' in out and 'its home/.claude' in out and 'reference-only' in out
    for spelled in (legacy.home, legacy.home.replace('\\', '/')):
        assert spelled not in said + out


def test_a_refusal_and_a_missing_home_copy_nothing(legacy, capsys, monkeypatch):
    assert cli.main(['migrate', 'snapshot']) == 2
    monkeypatch.setattr(inventory, '_remote_drive', lambda p: True)
    assert cli.main(args(legacy)) == 2
    assert 'nothing was copied' in capsys.readouterr().err
    assert not os.path.exists(store.root())


def test_snapshot_imports_no_old_loader(legacy, tmp_path):
    decoy = tmp_path / 'decoy'
    write(str(decoy / '.claude' / 'archeus.json'), b'{not json')
    env = dict(os.environ, HOME=str(decoy), USERPROFILE=str(decoy),
               CLAUDE_CONFIG_DIR=str(decoy / '.claude'))
    code = ('import sys\n'
            'from claude_sessions.cli import dispatch\n'
            'try:\n'
            '    dispatch(["archeus", "migrate", "snapshot", "--home", sys.argv[1]])\n'
            'except SystemExit as e:\n'
            '    assert e.code == 0, e.code\n'
            'bad = [m for m in sys.modules if m.split(".")[0] == "claude_sessions"\n'
            '       and m not in ("claude_sessions", "claude_sessions.cli")]\n'
            'assert not bad, bad\n')
    r = subprocess.run([sys.executable, '-c', code, legacy.home], cwd=ROOT, env=env,
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    assert os.listdir(str(decoy / '.claude')) == ['archeus.json']


def differ(a, b, capsys):
    """{answer: the files it was said about, the counts line} of `migrate diff`."""
    assert cli.main(['migrate', 'diff', a, b]) == 0
    lines = capsys.readouterr().out.splitlines()
    got = {}
    for line in (x for x in lines[:-1] if not x.startswith('not looked at')):
        answer, place = re.match(r'(unchanged|changed|new|gone|not compared) +(.*)', line).groups()
        got.setdefault(answer, []).append(place.split('  ')[0])
    return got, lines[-1]


def test_diff_says_unchanged_changed_new_and_gone_per_file(legacy, capsys):
    plan = at(legacy, '.archeus', 'plan-latest.md', project=0)
    a, m, _ = take(legacy, capsys)
    total = len(m['items'])
    write(plan, b'another plan\n')
    write(at(legacy, 'notes', 'added.md', project=0), b'new\n')
    os.remove(at(legacy, 'next-handoff.md', project=0))
    log = at(legacy, '.archeus', 'bash-log.txt', project=0)       # D: known by its hash
    write(log, b'other commands\n')
    os.utime(graph_of(legacy), ns=(1, 1))                         # touched, not changed
    b, _m, _ = take(legacy, capsys)
    got, counts = differ(a, b, capsys)
    assert sorted(got['changed']) == ['project1/.archeus/bash-log.txt',
                                      'project1/.archeus/plan-latest.md']
    assert got['new'] == ['project1/notes/added.md']
    assert got['gone'] == ['project1/next-handoff.md']
    assert 'project1/.archeus/memory/graph.json' in got['unchanged']
    unread = len(got['not compared'])
    assert counts == 'unchanged %d, changed 2, new 1, gone 1, not compared %d' % (
        total - 3 - unread, unread)


def test_diff_follows_a_project_whose_number_moved(legacy, capsys):
    a, _m, _ = take(legacy, capsys)
    write(os.path.join(legacy.root, 'aaa', 'CLAUDE.md'), b'x\n')
    legacy.projects.append(os.path.join(legacy.root, 'aaa'))      # sorts first: ids shift
    b, _m, _ = take(legacy, capsys)
    got, _counts = differ(a, b, capsys)
    assert not {'new', 'changed', 'gone'} & set(got)
    assert 'project2/CLAUDE.md' in got['unchanged']         # alpha, under its second number


def test_diff_never_calls_a_file_unchanged_that_was_not_read(legacy, capsys, monkeypatch):
    plan = at(legacy, '.archeus', 'plan-latest.md', project=0)
    a, _m, _ = take(legacy, capsys)
    real, count = snapshot._once, []

    def once(p, upto):
        got = real(p, upto)
        if os.path.normpath(p) == plan and upto is None:
            count.append(p)
            write(plan, b'x' * len(count))
        return got
    monkeypatch.setattr(snapshot, '_once', once)
    b, _m, _ = take(legacy, capsys)
    assert differ(b, b, capsys)[0]['changed'] == ['project1/.archeus/plan-latest.md']


def test_diff_of_what_is_no_snapshot_is_refused(legacy, capsys):
    a, _m, _ = take(legacy, capsys)
    assert cli.main(['migrate', 'diff', a, store.put(b'{"kind": "other"}')]) == 2
    assert 'no inventory or snapshot' in capsys.readouterr().err
    assert cli.main(['migrate', 'diff', a]) == 2


def test_a_file_that_had_to_be_copied_and_was_not_is_said_with_why(legacy, capsys):
    write(at(legacy, 'notes', 'old.md', project=0), b'a\0b')
    said = take(legacy, capsys)[2]
    lines = [x for x in said.splitlines() if x.startswith('not copied: ')]
    assert [x for x in lines if x.endswith('project1/notes/old.md  not plain text')]
    assert [x for x in lines if OLD.split('/')[-1] in x and 'parse' in x]
    assert not [x for x in lines if 'transcript' in x or '.jsonl' in x]     # D is never meant to be


def test_a_file_that_is_not_utf8_is_copied_and_marked(legacy, capsys):
    note = at(legacy, 'notes', 'old.md', project=0)
    write(note, b'caff\xe8\r\n')
    item = items(take(legacy, capsys)[1])[note]
    assert (item['classification'], item['encoding']) == ('copied', 'latin-1')
    assert store.get(item['blob']) == b'caff\xe8\r\n'
    assert 'encoding' not in items(take(legacy, capsys)[1])[graph_of(legacy)]


def test_a_changed_copy_is_redacted_even_when_no_place_is_listed(legacy, capsys, monkeypatch):
    monkeypatch.setattr(secrets, 'clean', lambda data, settings, name: (data[1:], [], None))
    item = items(take(legacy, capsys)[1])[graph_of(legacy)]
    assert item['classification'] == 'redacted' and not {'sha256', 'size'} & set(item)


def hashed(data):
    return hashlib.sha256(data).hexdigest()


def test_diff_never_says_unchanged_for_content_it_does_not_know(legacy, capsys):
    login = at(legacy, '.claude', '.credentials.json')
    other = at(legacy, '.claude', 'something-new.bin')
    plan = at(legacy, '.archeus', 'plan-latest.md', project=0)
    write(os.path.join(legacy.home, '.claude', 'plugins', 'a.md'), b'x')
    before = read(plan)
    a, _m, _ = take(legacy, capsys)
    write(login, b'another login of another length entirely')
    write(os.path.join(legacy.home, '.claude', 'plugins', 'b.md'), b'y')
    write(other, b'longer than it was before this run')
    write(plan, b'another plan\n')
    b, _m, _ = take(legacy, capsys)
    got, counts = differ(a, b, capsys)
    assert {'claude1/.credentials.json', 'claude1/plugins'} <= set(got['not compared'])
    assert 'claude1/something-new.bin' in got['changed']          # its size moved
    assert not {'claude1/.credentials.json', 'claude1/plugins',
                'claude1/something-new.bin'} & set(got['unchanged'])
    assert counts.endswith('not compared %d' % len(got['not compared']))
    assert cli.main(['migrate', 'diff', a, b]) == 0
    line = [x for x in capsys.readouterr().out.splitlines() if 'plan-latest.md' in x
            and x.startswith('changed') and 'project1' in x]
    assert line[0].endswith('%s -> %s' % (hashed(before), hashed(b'another plan\n')))


def test_diff_of_a_redacted_file_says_the_hidden_values_were_not_compared(legacy, capsys):
    a, _m, _ = take(legacy, capsys)
    legacy.settings({'accounts': [{'name': 'work', 'dir': at(legacy, 'work-account')}],
                     'provider_api_key': FAKE_KEY + '-rotated'})
    b, _m, _ = take(legacy, capsys)
    assert cli.main(['migrate', 'diff', a, b]) == 0
    out = capsys.readouterr().out.splitlines()
    line = [x for x in out if x.split()[-1:] and '/archeus.json' in x]
    assert line[0].startswith('unchanged') and line[0].endswith('(hidden values not compared)')
    assert FAKE_KEY not in '\n'.join(out)


def test_a_root_only_one_snapshot_looked_at_is_one_line_not_gone_files(legacy, capsys):
    both = list(legacy.projects)
    a, _m, _ = take(legacy, capsys)
    legacy.projects = both[1:]                        # alpha is left out: beta becomes project1
    os.remove(os.path.join(both[1], 'next-handoff.md'))
    b, _m, _ = take(legacy, capsys)
    for one, two, which in ((a, b, 'second'), (b, a, 'first')):
        assert cli.main(['migrate', 'diff', one, two]) == 0
        lines = capsys.readouterr().out.splitlines()
        said = [x for x in lines if x.startswith('not looked at')]
        assert len(said) == 1 and said[0].startswith('not looked at in the %s snapshot: ' % which)
        assert said[0].endswith('alpha')
        counts = lines[-1]
        assert ('gone 1' if which == 'second' else 'gone 0') in counts
        assert ('new 0' if which == 'second' else 'new 1') in counts


def test_a_login_only_home_root_is_not_reported_as_not_looked_at(legacy, capsys):
    a, _m, _ = take(legacy, capsys)
    for name in ('.claude.json', '.claude.json.backup'):
        os.remove(at(legacy, name))
    b, _m, _ = take(legacy, capsys)
    assert cli.main(['migrate', 'diff', a, b]) == 0
    out = capsys.readouterr().out
    assert 'not looked at' not in out and 'gone 2' in out


def test_a_key_in_a_file_or_folder_name_reaches_no_manifest_or_output(legacy, capsys):
    other = 'ghp_' + 'fake9' * 6
    for name, data in ((TOKEN, b'one'), (other, b'two')):
        write(at(legacy, 'notes', name + '.md', project=0), data)
    legacy.projects.append(os.path.join(legacy.root, 'p-' + TOKEN))
    write(os.path.join(legacy.projects[-1], 'CLAUDE.md'), b'x')
    sha, m, said = take(legacy, capsys)
    assert cli.main(['migrate', 'report', sha]) == 0
    assert cli.main(['migrate', 'diff', sha, sha]) == 0
    out = said + capsys.readouterr().out
    real = [r.pop('at') for r in m['roots']]                   # the one place a folder stays real
    assert any(TOKEN in p for p in real)
    for piece in (TOKEN, other):
        assert piece not in out + json.dumps(m)
    named = sorted(i['path'] for i in m['items'] if '[redacted]' in i['path'])
    assert named == ['notes/[redacted].md', 'notes/[redacted].md #2']
    kept = {store.get(i['blob']) for i in m['items'] if i['path'] in named}
    assert kept == {b'one', b'two'}


def test_a_growing_log_with_no_whole_line_is_not_stored_empty(legacy, capsys, monkeypatch):
    log = at(legacy, '.archeus', 'session-log.md', project=0)
    write(log, b'no newline yet')

    def grow():
        with open(log, 'ab') as f:
            f.write(b' and more')
    between_the_reads(monkeypatch, log, grow)
    item = items(take(legacy, capsys)[1])[log]
    assert (item['status'], item['classification']) == ('changed-during-snapshot', 'excluded')
    assert 'blob' not in item


@pytest.mark.parametrize('name', ('notes/sub/n.md', 'docs/sub/n.md'))       # copied, and only hashed
def test_a_folder_swapped_for_a_link_after_the_walk_is_not_followed_out(name, legacy, capsys,
                                                                        monkeypatch):
    path = at(legacy, *name.split('/'), project=0)
    write(path, b'inside')
    outside = os.path.join(legacy.root, 'elsewhere')
    write(os.path.join(outside, 'n.md'), b'outside the source')
    real = inventory.scan

    def scan(*a):
        got = real(*a)
        shutil.rmtree(os.path.dirname(path))
        link(outside, os.path.dirname(path))
        return got
    monkeypatch.setattr(inventory, 'scan', scan)
    item = items(take(legacy, capsys)[1])[path]
    assert (item['status'], item['classification']) == ('changed-during-snapshot', 'excluded')
    assert not {'blob', 'sha256'} & set(item)
    assert not store.intact(hashed(b'outside the source'))


def rot_the_copy_of(monkeypatch, wanted):
    """Damage the blob of the bytes *wanted* picks, right after it is stored."""
    real = store.put

    def put(data, home=None):
        sha = real(data, home)
        if wanted(data):
            with open(store.path_for(sha, home), 'ab') as f:
                f.write(b'rot')
        return sha
    monkeypatch.setattr(store, 'put', put)


def test_a_record_piece_that_does_not_read_back_leaves_no_snapshot(legacy, capsys, monkeypatch):
    record = b'{"name":"a"}'
    write(graph_of(legacy), b'{"entities":[%s]}' % record)
    rot_the_copy_of(monkeypatch, lambda data: data == record)
    assert cli.main(args(legacy)) == 1
    assert 'read back' in capsys.readouterr().err
    assert stored_snapshots() == []


def test_a_manifest_that_does_not_read_back_is_not_handed_out(legacy, capsys, monkeypatch):
    rot_the_copy_of(monkeypatch, lambda data: snapshot.KIND.encode() in data)
    assert cli.main(args(legacy)) == 1
    out = capsys.readouterr()
    assert 'manifest did not read back' in out.err and not out.out


def test_a_file_swapped_between_the_look_and_the_open_is_not_copied(legacy, capsys,
                                                                    monkeypatch):
    plan = at(legacy, '.archeus', 'plan-latest.md', project=0)
    other = os.path.join(legacy.root, 'elsewhere.md')
    write(other, b'another file')
    real = inventory._open_read
    monkeypatch.setattr(inventory, '_open_read', lambda p: real(
        other if os.path.normpath(p) == plan else p))
    item = items(take(legacy, capsys)[1])[plan]
    assert (item['status'], item['classification']) == ('changed-during-snapshot', 'excluded')
    assert not store.intact(hashed(b'another file'))


def recorded(manifest, under):
    return sorted(i['path'] for i in manifest['items'] if i['path'].startswith(under))


def test_an_ordinary_name_with_a_token_head_inside_a_word_is_recorded_as_it_is(legacy, capsys):
    names = ['notes/task-management.md', 'notes/risk-assessment.md', 'notes/desk-migration.md']
    for name in names:
        write(at(legacy, *name.split('/'), project=0), name.encode())
    m = take(legacy, capsys)[1]
    assert [n for n in recorded(m, 'notes/') if 'redacted' in n] == []
    assert set(names) <= set(recorded(m, 'notes/'))


@pytest.mark.parametrize('name,shown', (
    ('sk-' + 'fake' * 3 + '.md', '[redacted].md'),
    ('my-sk-' + 'fake' * 3 + '.md', 'my-[redacted].md'),
    ('task-ghp_' + 'fake' * 3 + '.md', 'task-[redacted].md'),   # a token behind a mid-word match
    ('db_pass=fake1.md', 'db_pass=[redacted]'),
    ('PGPASSWORD=fake1.md', 'PGPASSWORD=[redacted]'),
), ids=('start', 'after-dash', 'behind', 'key', 'glued-key'))
def test_a_key_at_the_edge_of_a_word_in_a_name_is_masked(name, shown, legacy, capsys):
    write(at(legacy, 'notes', name, project=0), b'x')
    assert 'notes/' + shown in recorded(take(legacy, capsys)[1], 'notes/')


def test_a_masked_value_does_not_eat_the_folders_after_it(legacy, capsys):
    name = 'notes/password=fake1/deploy.md'
    write(at(legacy, *name.split('/'), project=0), b'x')
    m = take(legacy, capsys)[1]
    assert 'notes/password=[redacted]/deploy.md' in recorded(m, 'notes/')


def test_files_whose_names_are_masked_alike_are_not_told_apart(legacy, capsys):
    paths = [at(legacy, 'notes', 'ghp_' + fake * 4 + '.md', project=0)
             for fake in ('fake1', 'fake2')]
    for n, path in enumerate(paths):
        write(path, b'file %d' % n)
    a, m, _ = take(legacy, capsys)
    assert len([n for n in recorded(m, 'notes/') if '[redacted]' in n]) == 2
    os.remove(paths[0])
    b, _m, _ = take(legacy, capsys)
    got, _counts = differ(a, b, capsys)
    alike = [line for lines in got.values() for line in lines if '[redacted]' in line]
    assert len(alike) == 2 and set(alike) <= set(got['not compared'])


def test_diff_names_the_removed_file_and_no_other(legacy, capsys):
    paths = [at(legacy, 'notes', n, project=0) for n in ('task-management.md', 'task-migration.md')]
    for n, path in enumerate(paths):
        write(path, b'file %d' % n)        # nothing to redact: each is found by its hash
    a, _m, _ = take(legacy, capsys)
    for gone in paths:                  # whichever sorts first: the other one never moves
        other = paths[1 - paths.index(gone)]
        data = read(gone)
        os.remove(gone)
        b, m, _ = take(legacy, capsys)
        got, _counts = differ(a, b, capsys)
        assert len(got['gone']) == 1 and 'changed' not in got and 'new' not in got
        kept = [i for i in m['items'] if i['path'].startswith('notes/')
                and i.get('sha256') == hashed(read(other))]
        assert 'project1/' + kept[0]['path'] in got['unchanged']
        write(gone, data)
