"""P22-43 (Q469): the disk clean-up shows what it would remove, and removes exactly that.

It deletes files, so every home here is a temporary folder of this test, and the
fixture fails if the clean-up would walk anything else."""

import json
import os
import subprocess
import sys
import tempfile
import threading
import time

import pytest

from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from claude_sessions import config, diskgc
from v1.judge.http import TempCore, request

OLD = time.time() - 100 * 86400
SAID = 'words-that-must-stay-private'


def put(path, text='x' * 10, age=OLD):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')
    os.utime(path, (age, age))
    return path


def talk(home, sid, cwd='/srv/code/garden', age=OLD):
    line = json.dumps({'type': 'user', 'cwd': cwd, 'message': {'content': SAID}})
    return put(home / 'projects' / 'enc-of-a-folder' / ('%s.jsonl' % sid), line + '\n', age)


def link_folder(at, target):
    at.parent.mkdir(parents=True, exist_ok=True)
    if sys.platform == 'win32':                 # a junction needs no privilege
        subprocess.run(['cmd', '/c', 'mklink', '/J', str(at), str(target)], check=True,
                       capture_output=True)
    else:
        os.symlink(target, at, target_is_directory=True)


@pytest.fixture
def home(tmp_path, monkeypatch, no_real_claude_account):
    """The default login, and nothing else any code can take for a Claude home."""
    login = tmp_path / 'login'
    login.mkdir()
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(login))
    monkeypatch.setattr(config, 'config_dir', str(login))
    monkeypatch.setattr(config, '_USERPROFILE', str(tmp_path / 'profile'))
    try:
        from archeus.core.application import cleanup
    except ImportError:                         # the base: each test fails on its own
        return login
    filtered, unfiltered = cleanup.roots, no_real_claude_account

    def only_temporary(conn):
        got = unfiltered(conn)
        assert all(os.path.realpath(p).startswith(os.path.realpath(str(tmp_path)))
                   for _label, p in got), 'a test would walk a folder it did not make'
        return filtered(conn)
    monkeypatch.setattr(cleanup, 'roots', only_temporary)
    return login


@pytest.fixture
def tc(archeus_home, home):
    server = TempCore(archeus_home).start()
    yield server
    server.stop(kill=True)


_n = [0]


def post(tc, path, body=None, token=None, key=True):
    body = dict(body or {})
    if key:
        _n[0] += 1
        body['idempotency_key'] = 'k%d' % _n[0]
    return request(tc.base_url, 'POST', path, body=body,
                   token=tc.token if token is None else token)


def look(tc, token=None):
    r = post(tc, '/v1/disk-cleanup/preview', token=token, key=False)
    assert r.status == 200, r.body
    return r.json()


def remove(tc, preview, groups=('caches',), token=None):
    return post(tc, '/v1/disk-cleanup/apply',
                {'preview_id': preview['preview_id'], 'groups': list(groups)}, token=token)


def removed(tc, preview, groups=('caches',)):
    r = remove(tc, preview, groups)
    assert r.status == 200 and r.json()['state'] == 'done', r.body
    return r.json()


def leftovers(home):
    return [put(home / 'file-history' / 'aaaa' / 'f1'), put(home / 'paste-cache' / 'h.txt'),
            put(home / 'shell-snapshots' / 's.sh'), put(home / 'session-env' / 'bbbb' / 'e')]


def projects(account):
    return sorted(c['project'] for c in account['conversations'])


def token(tc, scopes):
    code = tc.http('POST', '/v1/devices/launch/code', body={'scopes': scopes}).json()['code']
    return request(tc.base_url, 'POST', '/v1/devices/launch/redeem',
                   body={'code': code, 'platform': 'web'}).json()['token']


def record(tc, tmp_path, ref, **kw):
    r = post(tc, '/v1/sessions', dict({'harness_id': 'claude_code', 'cwd': str(tmp_path),
                                       'provider_session_ref': ref}, **kw))
    return r


def seed(tc, *rows):
    """Session rows as another part of Core would have written them."""
    who = Ref('user_device', ids.new_id('principal'))

    def write(tx, **_):
        for row in rows:
            tx.insert(row, actor=who)
        first = next(r for r in rows if isinstance(r, entities.Session))
        tx.append(new_event('session.observed', Ref('session', first.id), who, payload={},
                            workspace=ids.GLOBAL_WORKSPACE))
    tc.core.db.writer.execute(write, {})


def session(ref, **kw):
    return entities.Session(id=ids.new_id('session'), harness_id='claude_code',
                            workspace_id=ids.GLOBAL_WORKSPACE, cwd='.', mode='manual',
                            provider_session_ref=ref, **dict({'state': 'CLOSED'}, **kw))


def test_the_preview_removes_nothing_and_counts_by_account_and_group(tc, home, tmp_path):
    files = leftovers(home) + [talk(home, 'old-one')]
    young = put(home / 'paste-cache' / 'young.txt', age=time.time())
    got = look(tc)
    assert got['state'] == 'ready' and got['preview_id']
    assert all(f.is_file() for f in files + [young])
    (a,) = got['accounts']
    assert (a['account'], a['days'], a['skipped']) == ('default', 30, None)
    assert a['days_from'] == 'default'
    assert {s['store']: s['files'] for s in a['caches']} == {
        'file-history': 1, 'paste-cache': 1, 'shell-snapshots': 1, 'session-env': 1}
    assert got['caches'] == {'files': 4, 'bytes': 40}
    assert projects(a) == ['garden'] and a['conversations'][0]['date'] == \
        time.strftime('%Y-%m-%d', time.gmtime(OLD))
    assert got['conversations']['files'] == 1


def test_the_age_limit_is_the_persons_own_and_says_so(tc, home):
    put(home / 'settings.json', json.dumps({'cleanupPeriodDays': 365}))
    put(home / 'paste-cache' / 'h.txt')                 # 100 days: kept at 365
    got = look(tc)
    assert (got['accounts'][0]['days'], got['accounts'][0]['days_from']) == (365, 'settings')
    assert got['caches']['files'] == 0


def test_apply_removes_exactly_what_was_shown(tc, home):
    files = leftovers(home)
    chat = talk(home, 'old-one')
    got = look(tc)
    later = put(home / 'paste-cache' / 'later.txt')     # old enough, but never shown
    done = removed(tc, got)
    assert not any(f.exists() for f in files) and later.is_file()
    assert chat.is_file(), 'conversations are not selected unless asked'
    assert (done['removed'], done['bytes'], done['kept'], done['failed']) == (4, 40, 0, 0)
    done = removed(tc, look(tc), ['conversations'])
    assert not chat.exists() and later.is_file() and done['removed'] == 1


def test_a_file_that_changed_after_the_preview_stays_and_is_counted(tc, home):
    grown = put(home / 'paste-cache' / 'a.txt')
    touched = put(home / 'paste-cache' / 'b.txt')
    goes = put(home / 'paste-cache' / 'c.txt')
    got = look(tc)
    put(grown, 'x' * 99)                                # same time, another size
    os.utime(touched, (OLD + 60, OLD + 60))
    done = removed(tc, got)
    assert grown.is_file() and touched.is_file() and not goes.exists()
    assert (done['removed'], done['kept']) == (1, 2)


def test_referenced_recorded_running_and_recent_conversations_are_never_offered(tc, home,
                                                                                tmp_path):
    named = talk(home, 'named', '/srv/code/named')
    put(named.parent / 'named.name', 'n')
    put(home / 'projects' / 'last-session.json', json.dumps([{'session_id': 'listed'}]), time.time())
    talk(home, 'listed', '/srv/code/listed')
    talk(home, 'recorded', '/srv/code/recorded')
    talk(home, 'archived', '/srv/code/archived')
    talk(home, 'running', '/srv/code/running')
    talk(home, 'recent', '/srv/code/recent', age=time.time())
    put(home / 'file-history' / 'recorded' / 'snap')
    put(home / 'session-env' / 'running' / 'snap')
    talk(home, 'free', '/srv/code/free')
    mid, pid, tid = (ids.new_id(k) for k in ('mission', 'plan', 'task'))
    seed(tc, session('RECORDED'), session('archived', archived_at='2026-01-01T00:00:00Z'),
         entities.Mission(id=mid, workspace_id=ids.GLOBAL_WORKSPACE, title='M', objective='o',
                          state='EXECUTING'),
         entities.Plan(id=pid, mission_id=mid, state='APPROVED'),
         entities.Task(id=tid, plan_id=pid, mission_id=mid, key='t', title='T',
                       kind='code_change', state='RUNNING', max_attempts=2),
         entities.Execution(id=ids.new_id('execution'), task_id=tid, mission_id=mid, plan_id=pid,
                            attempt=1, state='PAUSED', harness_id='claude_code',
                            adapter_state={'session': 'running'}))
    got = look(tc)
    assert projects(got['accounts'][0]) == ['free']
    assert got['caches']['files'] == 0
    removed(tc, got, ['caches', 'conversations'])
    assert (home / 'file-history' / 'recorded' / 'snap').is_file()
    assert len(list((home / 'projects' / 'enc-of-a-folder').glob('*.jsonl'))) == 6


def test_a_reference_made_after_the_preview_protects_its_file(tc, home):
    by_record, by_name, free = (talk(home, n) for n in ('by-record', 'by-name', 'free'))
    snap = put(home / 'file-history' / 'by-record' / 'snap')
    got = look(tc)
    seed(tc, session('by-record'))
    put(by_name.parent / 'by-name.name', 'mine')
    done = removed(tc, got, ['caches', 'conversations'])
    assert by_record.is_file() and by_name.is_file() and snap.is_file() and not free.exists()
    assert (done['removed'], done['kept']) == (1, 3)


def test_a_link_inside_the_folder_never_leads_outside_it(tc, home, tmp_path):
    outside = tmp_path / 'outside'
    precious = [put(outside / 'store' / 'p1'), put(outside / 'proj' / 'p2.jsonl', '{}\n'),
                put(outside / 'deep' / 'p3'), put(outside / 'swap' / 'h.txt')]
    link_folder(home / 'shell-snapshots', outside / 'store')       # a whole store
    link_folder(home / 'projects' / 'linked', outside / 'proj')
    link_folder(home / 'file-history' / 'aaaa', outside / 'deep')
    mine = put(home / 'paste-cache' / 'h.txt')
    got = look(tc)
    assert got['caches']['files'] == 1 and got['conversations']['files'] == 0
    # the folder of a shown file is swapped for a link before the removal
    os.rename(mine.parent, tmp_path / 'moved')
    link_folder(mine.parent, outside / 'swap')
    done = removed(tc, got, ['caches', 'conversations'])
    assert all(f.is_file() for f in precious) and (tmp_path / 'moved' / 'h.txt').is_file()
    assert (done['removed'], done['kept']) == (0, 1)


@pytest.mark.parametrize('broken', ['projects/enc-of-a-folder/tags.json',
                                    'projects/last-session.json', 'settings.json'])
def test_an_unreadable_reference_file_skips_that_account_and_says_so(tc, home, tmp_path, broken):
    other = tmp_path / 'second-login'
    other.mkdir()
    assert post(tc, '/v1/accounts', {'harness_id': 'claude_code', 'label': 'second',
                                     'auth_kind': 'subscription_oauth',
                                     'home_ref': str(other)}).status == 200
    mine, theirs = leftovers(home), leftovers(other)
    put(home / broken, '{not json')
    got = look(tc)
    by = {a['account']: a for a in got['accounts']}
    assert by['default']['skipped'] and not by['default']['caches']
    assert by['second']['skipped'] is None
    removed(tc, got)
    assert all(f.is_file() for f in mine) and not any(f.exists() for f in theirs)


def test_a_reference_file_that_breaks_after_the_preview_skips_the_account(tc, home):
    files = leftovers(home)
    got = look(tc)
    put(home / 'projects' / 'last-session.json', '{not json')
    done = removed(tc, got)
    assert all(f.is_file() for f in files) and done['removed'] == 0
    assert [s['account'] for s in done['skipped']] == ['default']


def test_unreadable_session_records_skip_every_account(tc, home, monkeypatch):
    from archeus.core.application import cleanup
    files = leftovers(home)

    def broken(db):
        raise OSError('disk')
    monkeypatch.setattr(cleanup, '_recorded', broken)
    got = look(tc)
    assert got['accounts'][0]['skipped'] and got['caches']['files'] == 0
    assert all(f.is_file() for f in files)


def test_an_unknown_or_expired_preview_is_refused(tc, home):
    files = leftovers(home)
    r = remove(tc, {'preview_id': 'f' * 64})
    assert r.status == 409 and 'look again' in r.json()['detail']['why'], r.body
    got = look(tc)
    tc.core.api.cleanup.clock = lambda: time.monotonic() + 3600
    r = remove(tc, got)
    assert r.status == 409 and 'look again' in r.json()['detail']['why'], r.body
    assert all(f.is_file() for f in files)


def test_two_applies_at_once_remove_once(tc, home, monkeypatch):
    files = leftovers(home)
    got = look(tc)
    calls, gate, real = [], threading.Event(), diskgc._remove

    def slow(path, cfg):
        calls.append(path)
        assert gate.wait(10)
        return real(path, cfg)
    monkeypatch.setattr(diskgc, '_remove', slow)
    out = []
    both = [threading.Thread(target=lambda: out.append(remove(tc, got).json())) for _ in range(2)]
    for t in both:
        t.start()
    threading.Event().wait(1.0)                 # both requests are in Core
    gate.set()
    for t in both:
        t.join(20)
    assert [o['removed'] for o in out] == [4, 4], out
    assert len(calls) == 4 and not any(f.exists() for f in files)
    assert removed(tc, got)['removed'] == 4 and len(calls) == 4        # and a third, later


def test_work_past_its_deadline_says_it_is_still_running(tc, home, monkeypatch):
    from archeus.core.application import cleanup
    leftovers(home)
    gate, real = threading.Event(), diskgc._sweep

    def slow(*a, **k):
        assert gate.wait(10)
        return real(*a, **k)
    monkeypatch.setattr(diskgc, '_sweep', slow)
    monkeypatch.setattr(cleanup, 'DEADLINE_S', 0.2)
    try:
        assert look(tc)['state'] == 'running'
        gate.set()
        time.sleep(0.5)
        got = look(tc)                          # the finished look, not a new one
        assert got['state'] == 'ready' and got['caches']['files'] == 4
    finally:
        gate.set()


def test_no_path_leaves_core_and_the_event_holds_counts_only(tc, home, tmp_path):
    leftovers(home)
    talk(home, 'gone', cwd=str(tmp_path / 'code' / 'garden'))
    put(home / 'projects' / 'enc-of-a-folder' / 'tags.json', '{}')
    got = look(tc)
    done = removed(tc, got, ['caches', 'conversations'])
    events = [e for e in tc.client().events(0) if e['type'] == 'disk.cleaned']
    assert len(events) == 1 and events[0]['payload'] == {
        'files': 5, 'bytes': done['bytes'], 'kept': 0, 'failed': 0, 'skipped_accounts': 0,
        'groups': ['caches', 'conversations'], 'stopped': False}
    said = json.dumps([got, done, events]).replace('\\\\', '/')
    for private in (str(tmp_path).replace('\\', '/'), tmp_path.name, 'enc-of-a-folder', SAID):
        assert private not in said, private
    assert projects(got['accounts'][0]) == ['garden']


def test_an_event_that_cannot_be_written_does_not_lose_the_outcome(tc, home, monkeypatch):
    from archeus.core.application import cleanup
    files = leftovers(home)
    got = look(tc)

    def broken(tx, **_):
        raise OSError('disk full')
    monkeypatch.setattr(cleanup, '_record', broken)
    assert removed(tc, got)['removed'] == 4
    assert not any(f.exists() for f in files)


def test_reading_needs_control_and_removing_needs_admin(tc, home):
    files = leftovers(home)
    r = post(tc, '/v1/disk-cleanup/preview', token=token(tc, ['observe']), key=False)
    assert r.status == 403 and r.json()['detail']['scope'] == 'control', r.body
    worker = token(tc, ['observe', 'control', 'approve'])
    got = look(tc, worker)
    r = remove(tc, got, token=worker)
    assert r.status == 403 and r.json()['detail']['scope'] == 'admin', r.body
    assert all(f.is_file() for f in files)


@pytest.mark.parametrize('groups', [[], ['everything'], ['caches', 'x']])
def test_only_the_two_groups_can_be_named(tc, home, groups):
    files = leftovers(home)
    assert remove(tc, look(tc), groups).status == 400
    assert all(f.is_file() for f in files)


# ── round 2: the review's findings, one test or more each ───────────────────

def test_a_conversation_referenced_during_a_removal_is_kept(tc, home, monkeypatch):
    first, second = talk(home, 'first'), talk(home, 'second')
    got = look(tc)
    real = diskgc._remove

    def and_name_the_other(path, cfg):
        for f in (first, second):
            if f.exists() and str(f) != path:
                put(f.parent / (f.stem + '.name'), 'mine')
        return real(path, cfg)
    monkeypatch.setattr(diskgc, '_remove', and_name_the_other)
    done = removed(tc, got, ['conversations'])
    assert (done['removed'], done['kept']) == (1, 1)
    assert len([f for f in (first, second) if f.exists()]) == 1


@pytest.mark.parametrize('where', ['enc-of-a-folder', 'enc-of-a-folder/archived'])
def test_a_conversation_written_lately_keeps_its_older_snapshots(tc, home, where):
    put(home / 'projects' / where / 'Live-One.jsonl', '{}\n', time.time())
    snaps = [put(home / 'file-history' / 'live-one' / 'a@v1'),
             put(home / 'session-env' / 'live-one' / 'e.sh')]
    got = look(tc)
    assert got['caches']['files'] == 0, got['accounts'][0]['caches']
    removed(tc, got)
    assert all(f.is_file() for f in snaps)


def test_a_conversation_written_after_the_preview_keeps_its_snapshots(tc, home):
    snap = put(home / 'file-history' / 'woken' / 'a@v1')
    got = look(tc)
    talk(home, 'woken', age=time.time())
    assert removed(tc, got)['removed'] == 0 and snap.is_file()


@pytest.mark.parametrize('value', [100000, 99999, '1e9', 0, -3, 'x', True, 1.5, None])
def test_a_limit_archeus_cannot_use_skips_the_account(tc, home, value):
    put(home / 'settings.json', json.dumps({'cleanupPeriodDays': value}))
    files = leftovers(home) + [talk(home, 'old')]
    got = look(tc)
    (a,) = got['accounts']
    assert a['skipped'] == 'its clean-up setting is not a number of days Archeus can use', a
    assert got['caches']['files'] == got['conversations']['files'] == 0
    removed(tc, got, ['caches', 'conversations'])
    assert all(f.is_file() for f in files)


@pytest.mark.parametrize('value, days', [(7, 7), ('45', 45), (30.0, 30)])
def test_a_limit_used_as_written_is_the_persons(tc, home, value, days):
    put(home / 'settings.json', json.dumps({'cleanupPeriodDays': value}))
    (a,) = look(tc)['accounts']
    assert (a['days'], a['days_from'], a['skipped']) == (days, 'settings', None)


@pytest.mark.parametrize('denied', ['paste-cache', 'enc-of-a-folder', 'projects'])
def test_a_folder_that_cannot_be_listed_skips_the_account(tc, home, monkeypatch, denied):
    put(home / 'paste-cache' / 'h.txt')
    talk(home, 'old')
    real = os.scandir

    def deny(path='.'):
        if os.path.basename(str(path)) == denied:
            raise PermissionError(13, 'denied')
        return real(path)
    monkeypatch.setattr(os, 'scandir', deny)
    (a,) = look(tc)['accounts']
    monkeypatch.setattr(os, 'scandir', real)
    assert a['skipped'] and not a['caches'] and not a['conversations'], a


@pytest.mark.parametrize('made', ['a file', 'nothing'])
def test_an_account_folder_that_is_no_folder_has_its_line(tc, home, tmp_path, made):
    other = tmp_path / 'not-a-login'
    if made == 'a file':
        put(other)
    assert post(tc, '/v1/accounts', {'harness_id': 'claude_code', 'label': 'gone',
                                     'auth_kind': 'subscription_oauth',
                                     'home_ref': str(other)}).status == 200
    by = {a['account']: a for a in look(tc)['accounts']}
    assert by['gone']['skipped'] == 'its folder could not be read', by


def test_a_removal_that_stops_says_what_it_removed_and_records_it(tc, home, monkeypatch):
    files = leftovers(home)
    got = look(tc)
    real, calls = diskgc._remove, []

    def second_breaks(path, cfg):
        calls.append(path)
        if len(calls) == 2:
            raise RuntimeError('injected')
        return real(path, cfg)
    monkeypatch.setattr(diskgc, '_remove', second_breaks)
    done = removed(tc, got)
    assert (done['stopped'], done['removed'], done['bytes']) == (True, 1, 10), done
    assert len([f for f in files if f.exists()]) == 3
    (event,) = [e for e in tc.client().events(0) if e['type'] == 'disk.cleaned']
    assert (event['payload']['stopped'], event['payload']['files']) == (True, 1)
    assert removed(tc, got) == done


def held_removal(tc, monkeypatch):
    """A removal that is still running when this returns."""
    from archeus.core.application import cleanup
    got = look(tc)
    gate, real = threading.Event(), diskgc._remove

    def slow(path, cfg):
        assert gate.wait(10)
        return real(path, cfg)
    monkeypatch.setattr(diskgc, '_remove', slow)
    usual = cleanup.DEADLINE_S
    monkeypatch.setattr(cleanup, 'DEADLINE_S', 0.2)
    assert remove(tc, got).json()['state'] == 'running'
    monkeypatch.setattr(cleanup, 'DEADLINE_S', usual)
    return got, gate


def release(tc, gate):
    gate.set()
    tc.core.api.cleanup._worker.join(10)


def test_a_list_does_not_expire_during_its_own_removal(tc, home, monkeypatch):
    leftovers(home)
    got, gate = held_removal(tc, monkeypatch)
    try:
        tc.core.api.cleanup.clock = lambda: time.monotonic() + 3600
        r = remove(tc, got)
        assert r.status == 200 and r.json()['state'] == 'running', r.body
    finally:
        release(tc, gate)
    r = remove(tc, got)
    assert r.status == 200 and r.json()['removed'] == 4, r.body


def test_looking_during_a_removal_says_so_and_the_outcome_is_not_lost(tc, home, monkeypatch):
    leftovers(home)
    _got, gate = held_removal(tc, monkeypatch)
    try:
        assert look(tc)['state'] == 'removing'
    finally:
        release(tc, gate)
    after = look(tc)
    assert after['state'] == 'ready' and after['removal']['removed'] == 4, after
    assert look(tc)['removal'] is None          # told once


def test_two_accounts_with_one_label_are_both_told(tc, home, tmp_path):
    made = []
    for n in ('one', 'two'):
        other = tmp_path / n
        other.mkdir()
        assert post(tc, '/v1/accounts', {'harness_id': 'claude_code', 'label': 'work',
                                         'auth_kind': 'subscription_oauth',
                                         'home_ref': str(other)}).status == 200
        leftovers(other)
        made.append(other)
    got = look(tc)
    for other in made:
        put(other / 'settings.json', '{not json')
    done = removed(tc, got)
    assert [s['account'] for s in done['skipped']] == ['work', 'work'], done


def test_the_guard_of_these_tests_fails_on_a_folder_they_did_not_make(tc, home):
    outside = tempfile.mkdtemp()                # empty, and outside this test's own folder
    try:
        assert post(tc, '/v1/accounts', {'harness_id': 'claude_code', 'label': 'outside',
                                         'auth_kind': 'subscription_oauth',
                                         'home_ref': outside}).status == 200
        r = post(tc, '/v1/disk-cleanup/preview', key=False)
        assert r.status == 409, r.body          # the fixture's assertion stopped the look
    finally:
        os.rmdir(outside)


def test_a_store_that_is_a_link_is_named_as_skipped(tc, home, tmp_path):
    precious = put(tmp_path / 'outside' / 'p')
    link_folder(home / 'shell-snapshots', precious.parent)
    put(home / 'paste-cache' / 'h.txt')
    got = look(tc)
    assert got['accounts'][0]['linked'] == ['shell-snapshots'] and got['caches']['files'] == 1
