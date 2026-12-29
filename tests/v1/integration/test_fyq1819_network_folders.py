"""Q511: a project may live on a network folder, and a slow or absent server holds up nothing.
The folders are searched before the database transaction, in a process given a time limit.

No test here touches a network or device path. Where one is written, the search is replaced
and every file call that is given it raises and is recorded."""
import builtins
import os
import stat
import subprocess
import threading
import time
from types import SimpleNamespace

import pytest

from archeus.api import auth
from archeus.core.application import world
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.core.world import inspection, worker
from archeus.infra import folders
from v1.judge.http import TempCore, request

TUNNEL = 'archeus.example.test'

pytestmark = pytest.mark.usefixtures('tool_homes')
#: a child that never answers, as a search of a server that is not answering
HANGS = 'import time; time.sleep(600)'


@pytest.fixture
def core(archeus_home):
    c = TempCore(archeus_home, remote_hosts=(TUNNEL,)).start()
    yield c
    c.stop()


def _repo(path):
    (path / '.git').mkdir(parents=True)
    return str(path)


def _create(core, roots, name='one', key=None, **kw):
    return core.http('POST', '/v1/projects', body={
        'name': name, 'root_paths': roots, 'idempotency_key': key or ids.new_ulid()}, **kw)


def _project(core, *roots, name='one'):
    r = _create(core, list(roots), name)
    assert r.status == 200, r.body
    return r.json()['project']


def _add(core, project, path, version=None, key=None, **kw):
    return core.http('POST', '/v1/projects/%s/folders' % project['id'], body={
        'path': path, 'expected_version': project['version'] if version is None else version,
        'idempotency_key': key or ids.new_ulid()}, **kw)


def _projects(core):
    return core.http('GET', '/v1/projects').json()['projects']


def _hang(monkeypatch, seconds=3):
    """The search never answers. `discover` blocks too, so a search that is still made in
    this process, inside the transaction, shows as one."""
    release = threading.Event()

    def blocks(_roots):
        release.wait(30)
        raise ValueError('released by the test')
    monkeypatch.setattr(inspection, 'discover', blocks)
    monkeypatch.setattr(inspection, '_CHILD', HANGS, raising=False)
    monkeypatch.setattr(inspection, 'WALK_SECONDS', seconds, raising=False)
    return release


@pytest.mark.parametrize('command', ['create', 'add'])
def test_a_search_that_hangs_holds_up_no_other_write_and_ends_at_the_limit(
        core, tmp_path, monkeypatch, command):
    project = _project(core, _repo(tmp_path / 'a'))
    b = _repo(tmp_path / 'b')
    before = _projects(core)
    release = _hang(monkeypatch)
    started, got = [], []
    real = subprocess.Popen
    monkeypatch.setattr(subprocess, 'Popen',
                        lambda *a, **k: started.append(real(*a, **k)) or started[-1])
    send = (lambda: _create(core, [b], 'two')) if command == 'create' else (
        lambda: _add(core, project, b))
    t = threading.Thread(target=lambda: got.append(send()))
    at = time.monotonic()
    t.start()
    try:
        time.sleep(0.5)
        assert t.is_alive()
        r = core.http('POST', '/v1/projects/%s/hide' % project['id'], body={
            'hidden': True, 'idempotency_key': ids.new_ulid()}, timeout=2)
        assert r.status == 200 and t.is_alive(), r.body
        t.join(20)
        assert time.monotonic() - at < 15
        r, = got
        assert r.status == 400, r.body
        assert r.json()['detail']['why'] == 'The folder did not answer in time. Nothing was saved.'
    finally:
        release.set()
        t.join(40)
    for p in started:
        p.wait(10)                  # the search was killed, not left behind
    now = core.http('GET', '/v1/projects?hidden=true').json()['projects']
    assert [p['root_paths'] for p in now] == [p['root_paths'] for p in before]


@pytest.mark.parametrize('before, after, why', [
    ("print('a start-up file says hello', end=''); ", "; print('and goodbye')", None),
    ('', '', 'The folder gave no readable answer. Nothing was saved.')])
def test_what_else_the_search_prints_is_never_what_the_person_reads(
        core, tmp_path, monkeypatch, before, after, why):
    a = _repo(tmp_path / 'a')
    # with a reason expected, a child that prints and never answers
    monkeypatch.setattr(inspection, '_CHILD', "print('noise')" if why else
                        before + inspection._CHILD + after)
    r = _create(core, [a])
    if why:
        assert r.status == 400 and r.json()['detail']['why'] == why, r.body
        assert _projects(core) == []
    else:
        assert r.status == 200, r.body


@pytest.mark.parametrize('make, why', [
    (lambda p: None, 'is not a folder'),
    (lambda p: p.mkdir(), 'no git repository at or under'),
    (lambda p: p.write_text('x'), 'is not a folder')], ids=['missing', 'empty', 'file'])
def test_creating_on_a_bad_root_is_refused_and_stores_nothing(core, tmp_path, make, why):
    make(tmp_path / 'x')
    r = _create(core, [str(tmp_path / 'x')])
    assert r.status == 400 and why in r.json()['detail']['why'], r.body
    assert _projects(core) == []


@pytest.mark.skipif(os.name != 'nt', reason='device addresses are Windows')
def test_a_link_to_a_device_is_refused_by_the_search(tmp_path, monkeypatch):
    link, looked = str(tmp_path / 'linked'), []
    real = os.lstat

    def lstat(p, *a, **k):
        if str(p) == link:
            return SimpleNamespace(st_mode=stat.S_IFLNK, st_file_attributes=0x400)
        assert not str(p).startswith('\\\\'), p
        return real(p, *a, **k)
    monkeypatch.setattr(os, 'lstat', lstat)
    monkeypatch.setattr(os, 'readlink', lambda p, *a, **k: r'\\.\pipe\fyq')
    monkeypatch.setattr(inspection, 'discover', lambda roots: looked.append(roots) or [])
    with pytest.raises(ValueError) as e:
        inspection.search([link])
    assert str(e.value) == folders.DEVICE and looked == []


def _no_search(monkeypatch):
    searched = []

    def never(roots):
        searched.append(roots)
        raise ValueError('searched')
    monkeypatch.setattr(inspection, 'walk', never, raising=False)
    monkeypatch.setattr(inspection, 'discover', never)
    return searched


def test_what_can_be_refused_without_the_folders_is_refused_without_a_search(
        core, tmp_path, monkeypatch):
    a, b = _repo(tmp_path / 'a'), str(tmp_path / 'b')
    project = _project(core, a)
    pid = ids.new_id('project')
    actor = core.core.system

    def archived(tx):
        tx.insert(entities.Project(id=pid, workspace_id=ids.GLOBAL_WORKSPACE, name='old',
                                   root_paths=(str(tmp_path / 'old'),), state='ARCHIVED'),
                  actor=actor)
        tx.append(new_event('project.created', Ref('project', pid), actor,
                            payload={'name': 'old', 'repositories': 0},
                            workspace=ids.GLOBAL_WORKSPACE, project=pid))
    core.core.db.writer.execute(archived)
    searched = _no_search(monkeypatch)
    monkeypatch.setattr(world, 'MAX_ROOTS', 2)
    for roots, why in ((['relative'], 'not absolute'), ([b + '\nc'], 'control character'),
                       ([a, b, b + 'c'], 'at most 2 root paths')):
        r = _create(core, roots, 'two')
        assert r.status == 400 and why in r.json()['detail']['why'], r.body
    r = _create(core, [b], '')
    assert r.status == 400, r.body
    for path, why in (('relative', 'Type a whole path'), (b + '\nc', 'control character'),
                      (a, 'already in this project'),
                      (os.path.join(a, 'in'), 'inside a folder of this project'),
                      (str(tmp_path), 'contains a folder of this project')):
        r = _add(core, project, path)
        assert r.status == 400 and why in r.json()['detail']['why'], r.body
    r = _add(core, project, b, version=project['version'] + 1)
    assert (r.status, r.json()['error']) == (409, 'version_conflict'), r.body
    r = _add(core, {'id': pid, 'version': 1}, b)
    assert 'archived' in r.json()['detail']['why'], r.body
    monkeypatch.setattr(world, 'MAX_ROOTS', 1)
    r = _add(core, project, b)
    assert 'at most 1 root paths' in r.json()['detail']['why'], r.body
    monkeypatch.setattr(world, 'MAX_ROOTS', 64)
    r = _add(core, project, b, token=_paired(core, auth.PAIR_SCOPES), headers={'Host': TUNNEL})
    assert (r.status, r.json()['error']) == (403, 'scope_required'), r.body
    assert searched == []


@pytest.mark.parametrize('command', ['create', 'add'])
def test_a_repository_registered_while_its_folder_was_searched_is_a_conflict(
        core, tmp_path, monkeypatch, command):
    project = _project(core, _repo(tmp_path / 'a'))
    b = _repo(tmp_path / 'b')
    real = inspection.walk

    def someone_else_first(roots):
        found = real(roots)
        monkeypatch.setattr(inspection, 'walk', real)
        _project(core, b, name='theirs')
        return found
    monkeypatch.setattr(inspection, 'walk', someone_else_first)
    r = _create(core, [b], 'two') if command == 'create' else _add(core, project, b)
    assert r.status == 409 and 'already registered' in r.json()['detail']['why'], r.body
    assert sorted(p['name'] for p in _projects(core)) == ['one', 'theirs']
    assert all(len(p['root_paths']) == 1 for p in _projects(core))


def test_a_repeated_key_is_answered_without_another_search(core, tmp_path, monkeypatch):
    a, b = _repo(tmp_path / 'a'), _repo(tmp_path / 'b')
    real, searched = inspection.walk, []
    monkeypatch.setattr(inspection, 'walk', lambda roots: searched.append(roots) or real(roots))
    one, two = (_create(core, [a], key='k1') for _ in range(2))
    assert (one.status, two.status) == (200, 200) and one.json() == two.json(), two.body
    project = one.json()['project']
    one, two = (_add(core, project, b, key='k2') for _ in range(2))
    assert (one.status, two.status) == (200, 200) and one.json() == two.json(), two.body
    assert len(searched) == 2
    r = _add(core, project, a, key='k2')            # the key again, for another request
    assert r.status == 400 and 'already used' in r.json()['detail']['why'], r.body
    assert len(searched) == 2


def test_a_root_named_twice_is_searched_once(core, tmp_path, monkeypatch):
    a = _repo(tmp_path / 'a')
    real, searched = inspection.walk, []
    monkeypatch.setattr(inspection, 'walk', lambda roots: searched.append(list(roots)) or real(roots))
    assert _create(core, [a, os.path.normcase(a), a + os.sep]).status == 200
    assert searched == [[a]]


# ── network folders: nothing below reaches the network ──

NETWORK = [r'\\fyqhost\share\work', '//fyqhost/share/work'] + ([r'Q:\work'] if os.name == 'nt' else [])


def _networked(path):
    text = str(path).replace('/', '\\')
    return 'fyqhost' in text or 'Q:' in text.upper()


@pytest.fixture
def net(archeus_home, monkeypatch):
    """(Core, the file calls that reached a network path, the searches asked for). Every
    stand-in outlives the Core."""
    looked, searched = [], []
    with pytest.MonkeyPatch.context() as mp:
        def guard(owner, name):
            real = getattr(owner, name)

            def stand_in(p, *a, **k):
                if _networked(p):
                    looked.append((name, str(p)))
                    raise OSError('not looked at in a test')
                return real(p, *a, **k)
            mp.setattr(owner, name, stand_in)

        def found(roots):
            roots = list(roots)
            searched.append(roots)
            return [[r, 'repo', r.casefold()] for r in roots]

        for owner, names in ((os, ('stat', 'lstat', 'scandir', 'listdir', 'readlink')),
                             (os.path, ('realpath', 'isdir', 'isfile', 'exists', 'lexists',
                                        'getsize')),
                             (builtins, ('open',)), (inspection, ('portable_key',))):
            for name in names:
                guard(owner, name)
        popen = subprocess.Popen

        def no_child(args, *a, **k):
            given = ' '.join(map(str, args)) + ' ' + str(k.get('cwd') or '')
            if _networked(given):
                looked.append(('Popen', given))
                raise OSError('not started in a test')
            return popen(args, *a, **k)
        mp.setattr(subprocess, 'Popen', no_child)
        # what a drive letter is: the table of this machine is not asked
        mp.setattr(folders, '_remote', lambda drive: drive.upper() == 'Q:')
        mp.setattr(inspection, 'walk', found, raising=False)
        mp.setattr(inspection, 'discover',
                   lambda roots: [(p, k) for p, k, _ in found(roots)])
        mp.setattr(worker.World, 'pass_once', lambda self: {'changed': 0})
        c = TempCore(archeus_home, remote_hosts=(TUNNEL,)).start()
        try:
            yield c, looked, searched
        finally:
            c.stop()


def _paired(core, scopes):
    code = core.http('POST', '/v1/devices/pair/start', body={'scopes': list(scopes)})
    assert code.status == 200, code.body
    r = request(core.base_url, 'POST', '/v1/devices/pair/redeem',
                body={'code': code.json()['code'], 'platform': 'web', 'pin': '482913'})
    return r.json()['token']


@pytest.mark.parametrize('path', NETWORK)
def test_a_network_folder_is_taken_from_this_computer(net, tmp_path, path):
    if os.name != 'nt' and path.startswith('\\'):
        pytest.skip('a backslash path is not a whole path there')
    core, looked, searched = net
    r = _create(core, [path], 'away')
    assert r.status == 200, (r.body, looked)
    project = _project(core, _repo(tmp_path / 'a'), name='here')
    other = path + '2'
    r = _add(core, project, other)
    assert r.status == 200, (r.body, looked)
    stored = os.path.abspath(other)
    assert r.json()['project']['root_paths'][1] == stored
    assert searched[0] == [path] and searched[-1] == [stored]
    r = _add(core, r.json()['project'], stored)
    assert 'already in this project' in r.json()['detail']['why'], r.body
    # a second network folder is compared with a stored one by its text
    r = _create(core, [path], 'again')
    assert r.status == 409 and 'already registered' in r.json()['detail']['why'], r.body
    assert looked == []


@pytest.mark.parametrize('path', NETWORK)
def test_a_network_folder_is_not_taken_from_another_device(net, tmp_path, monkeypatch, path):
    core, looked, searched = net
    project = _project(core, _repo(tmp_path / 'a'))
    mint = core.core.api.pairing.mint       # no pairing grants `admin` today: the code is widened
    monkeypatch.setattr(core.core.api.pairing, 'mint',
                        lambda grant: mint(dict(grant, scopes=list(auth.SCOPES))))
    token = _paired(core, auth.PAIR_SCOPES)
    del searched[:]
    monkeypatch.setattr(inspection, 'apart', lambda *a: looked.append(a))
    r = _add(core, project, path, token=token, headers={'Host': TUNNEL})
    if os.path.isabs(path):
        assert r.status == 422 and 'step-up' in r.json()['detail']['reason'], r.body    # Q522
    else:                   # outside Windows a backslash starts no path, so no PIN is asked
        assert r.status == 400 and r.json()['detail']['why'] == folders.NETWORK, r.body
    for headers in ({'Host': TUNNEL}, {}):
        r = _create(core, [path], 'away', token=token, headers=headers)
        assert r.status == 403, r.body
    assert searched == [] and looked == []


@pytest.mark.parametrize('device', [False, True])
def test_a_paired_device_is_never_this_computer(net, tmp_path, monkeypatch, device):
    """Also one that reaches the route on the loopback Host: the server refuses that today,
    and the route does not rest on it."""
    from archeus.api import routes
    core, looked, searched = net

    class Req:
        peer = '127.0.0.1'
        headers = {'Host': core.base_url.split('//')[1]}
        principal = {'paired': device}
        api = core.core.api
    assert routes._network_too(Req()) is (not device)


@pytest.mark.parametrize('path', [p for p in NETWORK if os.path.isabs(p)])
def test_the_create_route_itself_refuses_a_paired_device(net, path):
    """`_loopback` refuses it first today: the route does not rest on that alone."""
    from archeus.api import routes
    core, looked, searched = net

    class Req:
        peer = '127.0.0.1'
        headers = {'Host': core.base_url.split('//')[1]}
        principal = {'paired': True}
        api = core.core.api
        body = {'name': 'away', 'root_paths': [path]}

        def answered(self):
            return False

        def run(self, fn, kwargs):
            raise AssertionError('reached the writer')
    with pytest.raises(ValueError) as e:
        routes.create_project(Req())
    assert str(e.value) == folders.NETWORK
    assert searched == [] and looked == []


@pytest.mark.skipif(os.name != 'nt', reason='device addresses are Windows')
@pytest.mark.parametrize('path', [
    r'\\?\UNC\fyqhost\share', r'\\.\fyqhost', r'\??\UNC\fyqhost\share', r'\\?\Q:\work',
    r'Q:\work\NUL'])
def test_a_device_address_is_refused_from_this_computer_too(net, tmp_path, path):
    core, looked, searched = net
    project = _project(core, _repo(tmp_path / 'a'))
    del searched[:]
    r = _add(core, project, path)
    assert r.status == 400 and r.json()['detail']['why'] == folders.DEVICE, r.body
    r = _create(core, [path], 'away')      # some are not whole paths either, and say so
    assert r.status == 400, r.body
    assert searched == [] and looked == []


@pytest.mark.skipif(os.name != 'nt', reason='device addresses are Windows')
def test_a_link_to_a_share_is_not_a_device():
    assert folders._device(r'\\?\UNC\fyqhost\share', link=True) is None
    assert folders._device(r'\\?\UNC\fyqhost\share') == folders.DEVICE
    assert folders._device(r'\\.\pipe\x', link=True) == folders.DEVICE
