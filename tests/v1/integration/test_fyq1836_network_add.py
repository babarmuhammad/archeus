"""fyq1836 (Q522): a paired admin device adds a network folder to a project once its PIN is
given, and nothing looks at the folder before that.

Nothing here reaches the network. Every file call that is given a network path raises and is
recorded, and the process that would look at a folder is replaced: it answers from here and
records what it was asked."""
import base64
import builtins
import errno
import os
import pickle
import socket
import stat
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from archeus.api import auth, routes
from archeus.core.application import commands, resources, world
from archeus.core.domain import entities, ids
from archeus.core.domain.values import Ref
from archeus.core.world import inspection, worker
from archeus.cli.tui import present
from archeus.infra import folders
from archeus.infra.db import rows
from v1.judge.http import TempCore, request

TUNNEL = 'archeus.example.test'
PIN = '482913'
SAYS = ('Windows' if os.name == 'nt' else 'This computer') + ' signs in to the server this path names.'
NETWORK = ['//fyqhost/share/work'] + (
    [r'\\fyqhost\share\work', r'Q:\work'] if os.name == 'nt' else [])


def _networked(path):
    text = str(path).replace('/', '\\')
    return 'fyqhost' in text or 'Q:' in text.upper()


class Net:
    """What reached a network path, the looks asked for, and the answer to "is this one of
    Archeus's own folders, by the disk?"."""

    def __init__(self):
        self.touched, self.looks, self.same = [], [], False
        #: why the share is refused, and whether the own folders answer
        self.why, self.silent = None, False

    def apart(self, what, arg, seconds):
        if what == 'search':
            self.looks.append(('search', list(arg)))
            return {'found': [[r, 'repo', r.casefold()] for r in arg]}
        assert what == 'call', what
        fn, args = pickle.loads(base64.b64decode(arg))
        self.looks.append((fn.__name__, args[0]))
        if fn.__name__ == 'share_check':
            return {'found': [self.why, ['1:1']]}
        if self.silent:
            raise TimeoutError(what)
        return {'found': self.same}

    def looked(self):
        """The looks at network paths: a local folder's creation search is not one."""
        return [(k, p) for k, p in self.looks if _networked(p)]


@pytest.fixture
def net(archeus_home, tool_homes):
    n = Net()
    with pytest.MonkeyPatch.context() as mp:
        def guard(owner, name):
            real = getattr(owner, name)

            def stand_in(p, *a, **k):
                if _networked(p):
                    n.touched.append((name, str(p)))
                    raise OSError('not looked at in a test')
                return real(p, *a, **k)
            mp.setattr(owner, name, stand_in)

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
                n.touched.append(('Popen', given))
                raise OSError('not started in a test')
            return popen(args, *a, **k)
        mp.setattr(subprocess, 'Popen', no_child)
        mp.setattr(folders, '_remote', lambda drive: drive.upper() == 'Q:')
        mp.setattr(inspection, 'apart', n.apart)
        mp.setattr(worker.World, 'pass_once', lambda self: {'changed': 0})
        c = TempCore(archeus_home, remote_hosts=(TUNNEL,)).start()
        n.core = c
        try:
            yield n
        finally:
            c.stop()


def _project(core, tmp_path, *roots):
    local = tmp_path / ids.new_ulid()
    (local / '.git').mkdir(parents=True)
    r = core.http('POST', '/v1/projects', body={
        'name': ids.new_ulid(), 'root_paths': [str(local), *roots],
        'idempotency_key': ids.new_ulid()})
    assert r.status == 200, r.body
    return r.json()['project']


def _phone(core):
    code = core.http('POST', '/v1/devices/pair/start', body={'scopes': list(auth.SCOPES)})
    r = request(core.base_url, 'POST', '/v1/devices/pair/redeem',
                body={'code': code.json()['code'], 'platform': 'web', 'pin': PIN})
    assert r.status == 200, r.body
    return {'token': r.json()['token'], 'headers': {'Host': TUNNEL}}


def _add(core, project, path, pin=None, key=None, **kw):
    body = {'path': path, 'expected_version': project['version'],
            'idempotency_key': key or ids.new_ulid()}
    if pin is not None:
        body['step_up'] = pin
    return core.http('POST', '/v1/projects/%s/folders' % project['id'], body=body, **kw)


def _roots(core, project):
    return core.http('GET', '/v1/projects/%s' % project['id']).json()['root_paths']


def _nothing_was_looked_at(net):
    assert net.looked() == [] and net.touched == []


@pytest.mark.parametrize('path', NETWORK)
def test_without_the_pin_nothing_looks_and_the_refusal_says_why_it_asks(net, tmp_path, path):
    project = _project(net.core, tmp_path)
    r = _add(net.core, project, path, **_phone(net.core))
    assert r.status == 422 and r.json()['error'] == 'guard_failed', r.body
    reason = r.json()['detail']['reason']
    assert 'step-up' in reason and SAYS in reason, reason
    assert _roots(net.core, project) == project['root_paths']
    _nothing_was_looked_at(net)


def test_a_wrong_pin_looks_at_nothing_and_five_lock(net, tmp_path):
    project = _project(net.core, tmp_path)
    phone = _phone(net.core)
    for _ in range(5):
        r = _add(net.core, project, NETWORK[0], pin='000000', **phone)
        assert r.status == 422 and 'not accepted' in r.json()['detail']['reason'], r.body
    r = _add(net.core, project, NETWORK[0], pin=PIN, **phone)
    assert (r.status, r.json()['error']) == (429, 'step_up_locked'), r.body
    _nothing_was_looked_at(net)


@pytest.mark.parametrize('path', NETWORK)
def test_with_the_pin_it_is_added_and_a_replay_asks_nothing(net, tmp_path, path):
    project = _project(net.core, tmp_path)
    phone = _phone(net.core)
    key = ids.new_ulid()
    r = _add(net.core, project, path, pin=PIN, key=key, **phone)
    assert r.status == 200, (r.body, net.touched)
    stored = os.path.abspath(path)
    assert r.json()['project']['root_paths'][1:] == [stored]
    assert net.looked() == [('share_check', stored), ('same_files', stored),
                            ('search', [stored])]
    again = _add(net.core, project, path, key=key, **phone)
    assert again.status == 200 and again.json() == r.json(), again.body
    assert len(net.looked()) == 3
    # it is in the project now: said before the PIN is asked for
    r = _add(net.core, r.json()['project'], path, **phone)
    assert 'already in this project' in r.json()['detail']['why'], r.body
    assert len(net.looked()) == 3 and net.touched == []


def test_the_pin_is_asked_each_time(net, tmp_path):
    project = _project(net.core, tmp_path)
    phone = _phone(net.core)
    r = _add(net.core, project, NETWORK[0], pin=PIN, **phone)
    assert r.status == 200, r.body
    del net.looks[:]
    r = _add(net.core, r.json()['project'], NETWORK[0] + '2', **phone)
    assert r.status == 422 and r.json()['error'] == 'guard_failed', r.body
    _nothing_was_looked_at(net)


@pytest.mark.skipif(os.name != 'nt', reason='device addresses are Windows')
@pytest.mark.parametrize('path', [
    r'\\?\UNC\fyqhost\share', r'\\.\fyqhost', r'\??\UNC\fyqhost\share', r'\\?\Q:\work',
    r'Q:\work\NUL'])
def test_a_device_address_stays_refused_with_the_pin(net, tmp_path, path):
    project = _project(net.core, tmp_path)
    r = _add(net.core, project, path, pin=PIN, **_phone(net.core))
    assert r.status == 400 and r.json()['detail']['why'] == folders.NETWORK, r.body
    _nothing_was_looked_at(net)


@pytest.mark.parametrize('added', ['//fyqhost/share/homes/work', '//fyqhost/share/homes/work/x',
                                   '//fyqhost/share/homes'], ids=['is', 'inside', 'contains'])
def test_an_account_home_on_the_network_stays_refused_with_the_pin(net, tmp_path, added):
    core = net.core
    core.core.db.writer.execute(resources.register_account, {
        'actor': Ref('user_device', core.core.local['principal_id']), 'harness_id': 'fake',
        'label': 'away', 'auth_kind': 'api_key', 'home_ref': '//fyqhost/share/homes/work'}, timeout=30)
    project = _project(core, tmp_path)
    del net.touched[:]          # what registering the account read is not this route's
    r = _add(core, project, added, pin=PIN, **_phone(core))
    assert r.status == 400 and 'from this computer' in r.json()['detail']['why'], r.body
    _nothing_was_looked_at(net)


def test_a_share_that_is_one_of_the_own_folders_on_the_disk_is_refused(net, tmp_path):
    project = _project(net.core, tmp_path)
    net.same = True
    r = _add(net.core, project, NETWORK[0], pin=PIN, **_phone(net.core))
    assert r.status == 400 and 'from this computer' in r.json()['detail']['why'], r.body
    assert [k for k, _ in net.looked()] == ['share_check', 'same_files']   # nothing in it is read
    assert _roots(net.core, project) == project['root_paths']


@pytest.mark.parametrize('pin', [None, PIN])
def test_a_request_that_is_not_here_and_not_flagged_paired_gets_no_look(net, tmp_path, pin):
    """This computer's token through the remote Host: no PIN can be proven for it."""
    project = _project(net.core, tmp_path)
    core = net.core

    class Req:
        peer = '127.0.0.1'
        headers = {'Host': TUNNEL}
        principal = {'paired': False, 'device_id': core.core.local['principal_id'],
                     'principal_id': core.core.local['principal_id']}
        api = core.core.api
        params = {'id': project['id']}
        body = dict({'path': NETWORK[0], 'expected_version': project['version'],
                     'idempotency_key': ids.new_ulid()}, **({'step_up': pin} if pin else {}))
        proven = False

        def answered(self):
            return False

        def run(self, fn, kwargs):
            raise AssertionError('reached the writer')
    with pytest.raises(Exception) as e:
        routes.add_project_folder(Req())
    assert 'step-up' in str(getattr(e.value, 'result', e.value))
    _nothing_was_looked_at(net)


def test_the_command_itself_asks_the_pin_of_a_paired_device(net, tmp_path):
    project = _project(net.core, tmp_path)
    core = net.core.core
    _phone(net.core)
    with core.db.read() as conn:
        who, = [d.entity.principal_id for d in rows.where(conn, entities.Device)
                if d.entity.pin_hash]
    fut = core.db.writer.submit(world.add_folder, {
        'project_id': project['id'], 'path': NETWORK[0], 'expected_version': project['version'],
        'walked': [], 'actor': Ref('user_device', who)})
    with pytest.raises(Exception) as e:
        fut.result(30)
    assert 'step-up' in e.value.result.reason


def _link(target, link):
    if os.name == 'nt':
        import _winapi
        _winapi.CreateJunction(str(target), str(link))
    else:
        os.symlink(str(target), str(link))
    return str(link)


def test_the_disk_says_which_folder_a_path_is(tmp_path):
    """Local folders only: under another name (here a link) the file is the same one, which is
    what a share of this computer's own disk is too."""
    own = tmp_path / 'logins' / 'work'
    (own / 'in').mkdir(parents=True)
    (tmp_path / 'beside').mkdir()
    alias = _link(tmp_path / 'logins', tmp_path / 'alias')
    for path in (str(own), str(own / 'in'), str(tmp_path / 'logins'), str(tmp_path),
                 os.path.join(alias, 'work'), os.path.join(alias, 'work', 'in'), alias):
        assert inspection.same_files(path, [str(own)]), path
    for path in (str(tmp_path / 'beside'), str(tmp_path / 'missing')):
        assert not inspection.same_files(path, [str(own)]), path
    # an own folder that is not there yet is still contained by what would hold it
    assert inspection.same_files(alias, [str(tmp_path / 'logins' / 'none' / 'yet')])
    assert not inspection.same_files(str(tmp_path / 'beside'), [str(tmp_path / 'none')])


@pytest.mark.parametrize('why', ['HERE_SHARE', 'UNTOLD', 'NO_ID', 'NO_FOLDER'])
def test_a_share_the_look_judges_against_is_refused_and_nothing_else_is_asked(net, tmp_path, why):
    project = _project(net.core, tmp_path)
    net.why = getattr(inspection, why)
    r = _add(net.core, project, NETWORK[0], pin=PIN, **_phone(net.core))
    assert r.status == 400 and r.json()['detail']['why'] == net.why, r.body
    assert [k for k, _ in net.looked()] == ['share_check']
    assert _roots(net.core, project) == project['root_paths']


def test_an_own_folder_that_does_not_answer_is_not_blamed_on_the_typed_one(net, tmp_path):
    project = _project(net.core, tmp_path)
    net.silent = True
    r = _add(net.core, project, NETWORK[0], pin=PIN, **_phone(net.core))
    assert r.status == 400 and r.json()['detail']['why'] == world.OWN_SILENT, r.body
    assert [k for k, _ in net.looked()] == ['share_check', 'same_files']


def test_this_computer_is_not_asked_while_a_phone_with_a_pin_is_paired(net, tmp_path):
    project = _project(net.core, tmp_path)
    _phone(net.core)
    r = _add(net.core, project, NETWORK[0])
    assert r.status == 200, r.body
    assert net.looked() == [('search', [os.path.abspath(NETWORK[0])])] and net.touched == []


def test_a_device_paired_without_a_pin_is_told_the_way_out(net, tmp_path):
    project = _project(net.core, tmp_path)
    core = net.core.core
    token = auth.new_token()
    core.db.writer.execute(commands.register_device, {
        'actor': core.system, 'name': 'old', 'platform': 'web',
        'token_hash': auth.token_hash(token), 'scopes': tuple(auth.SCOPES), 'origin': 'paired',
        'expires_at': auth.iso_in(3600)}, timeout=30)
    r = _add(net.core, project, NETWORK[0], pin=PIN, token=token, headers={'Host': TUNNEL})
    reason = r.json()['detail']['reason']
    assert r.status == 422 and 'pair it again with a PIN' in reason, r.body
    assert SAYS not in reason
    _nothing_was_looked_at(net)


def test_a_local_link_that_leads_to_a_share_asks_the_pin(net, tmp_path):
    """No link is made: the two calls that read one answer for this name, so that nothing
    on the disk leads anywhere."""
    project = _project(net.core, tmp_path)
    phone = _phone(net.core)
    link = str(tmp_path / 'linked')
    with pytest.MonkeyPatch.context() as mp:
        lstat, readlink = os.lstat, os.readlink
        mp.setattr(os, 'lstat', lambda p, *a, **k: SimpleNamespace(
            st_mode=stat.S_IFLNK, st_file_attributes=0x400) if str(p) == link
            else lstat(p, *a, **k))
        mp.setattr(os, 'readlink', lambda p, *a, **k: NETWORK[-1 if os.name != 'nt' else 1]
                   if str(p) == link else readlink(p, *a, **k))
        r = _add(net.core, project, link, **phone)
        assert r.status == 422 and SAYS in r.json()['detail']['reason'], r.body
        _nothing_was_looked_at(net)
        assert [k for k, _ in net.looks] == ['search']          # the local project's creation
        r = _add(net.core, project, link, pin=PIN, **phone)
        assert r.status == 200, (r.body, net.touched)
        assert [k for k, _ in net.looks][1:] == ['share_check', 'same_files', 'search']
        assert net.touched == []


def test_the_words_name_windows_only_where_core_runs_on_it():
    on, off = world.signs_in(True), world.signs_in(False)
    assert on.count('Windows signs in') == 2 and 'Windows' not in off
    for said in (on, off):
        assert 'reads the folder again as long as it is in the project' in said
        assert 'each time without asking' in said
    assert 'folders, on this computer or on the network,' in present.ADMIN_WARNING


def test_only_adding_a_folder_takes_a_pin():
    text = (Path(__file__).parents[3] / 'clients/app/src/api/generated.ts').read_text(
        encoding='utf-8')
    for name, takes in (('Add', True), ('Remove', False), ('SetFirst', False)):
        body = text.split('interface %sProjectFolderRequest {' % name)[1].split('}')[0]
        assert ('step_up' in body) is takes, name


# ── the judgement of a share, in this process: every call that could leave it is replaced ──

def _away_text(path):
    return str(path).startswith(('\\\\', '//')) or str(path).upper().startswith('Q:')


class Names:
    """A computer called fyqbox: what names resolve to, and where paths finally lead."""

    def __init__(self):
        self.addresses, self.final, self.asked, self.resolved = {}, {}, [], []
        self.identity = SimpleNamespace(st_dev=1, st_ino=7)

    def getaddrinfo(self, name, port, *a, **k):
        self.asked.append(name)
        if name not in self.addresses:
            raise socket.gaierror('no such name')
        return [(socket.AF_INET6, socket.SOCK_DGRAM, 17, '', (a, 0, 0, 0)) if ':' in a
                else (socket.AF_INET, socket.SOCK_DGRAM, 17, '', (a, 0))
                for a in self.addresses[name]]


@pytest.fixture
def names(monkeypatch):
    n = Names()
    real_stat, real_realpath = os.stat, os.path.realpath

    def stat_(p, *a, **k):
        if not _away_text(p):
            return real_stat(p, *a, **k)
        if isinstance(n.identity, Exception):
            raise n.identity
        return n.identity

    def realpath(p, *a, **k):
        if not _away_text(p):
            return real_realpath(p, *a, **k)
        n.resolved.append(p)
        return n.final.get(p, p)
    monkeypatch.setattr(os, 'stat', stat_)
    monkeypatch.setattr(os.path, 'realpath', realpath)
    monkeypatch.setattr(folders, '_remote', lambda drive: drive.upper() == 'Q:')
    monkeypatch.setattr(socket, 'getaddrinfo', n.getaddrinfo)
    monkeypatch.setattr(socket, 'gethostname', lambda: 'FyqBox.example.test')
    monkeypatch.setenv('COMPUTERNAME', 'FYQBOX')
    return n


@pytest.mark.parametrize('server', [
    'localhost', 'LOCALHOST.', 'fyqbox', 'fyqbox.example.test', 'FyqBox.other.test',
    '127.0.0.1', '127.8.9.10', '--1.ipv6-literal.net', 'wsl$', 'wsl.localhost'])
def test_a_name_this_computer_goes_by_is_refused_from_the_text(names, server):
    assert inspection.share_check('//%s/share/work' % server) == [inspection.HERE_SHARE, None]
    assert names.asked == [] and names.resolved == []


@pytest.mark.parametrize('addresses, why', [
    (['127.0.0.2'], 'HERE_SHARE'), (['0.0.0.0'], 'HERE_SHARE'),
    (['192.0.2.1'], None),                      # a documentation address: no interface has it
    ([], 'UNTOLD'), (None, 'UNTOLD')], ids=['loopback', 'any', 'elsewhere', 'none', 'no-such-name'])
def test_any_other_name_is_judged_by_its_addresses(names, addresses, why):
    if addresses is not None:
        names.addresses['fyqhost'] = addresses
    got, named = inspection.share_check('//fyqhost/share/work')
    assert got == (why and getattr(inspection, why))
    assert names.asked[0] == 'fyqhost' and (named is None) is bool(why)


@pytest.mark.parametrize('error, why', [(None, 'HERE_SHARE'), (errno.EACCES, 'UNTOLD')])
def test_an_address_of_this_computer_is_one_it_can_listen_on(names, monkeypatch, error, why):
    bound = []

    class Socket:
        def __init__(self, *a):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

        def bind(self, address):
            bound.append(address)
            if error:
                raise OSError(error, 'refused')
    monkeypatch.setattr(socket, 'socket', Socket)
    names.addresses['fyqhost'] = ['192.0.2.7']
    assert inspection.share_check('//fyqhost/share/work')[0] == getattr(inspection, why)
    assert bound == [('192.0.2.7', 0)]


@pytest.mark.skipif(os.name != 'nt', reason='drives and UNC finals are Windows')
@pytest.mark.parametrize('typed, final, why', [
    (r'Q:\work', r'\\localhost\share\work', 'HERE_SHARE'),
    (r'Q:\work', r'\\?\UNC\fyqbox\share\work', 'HERE_SHARE'),
    (r'Q:\work', r'C:\work', 'HERE_SHARE'),
    (r'Q:\work', r'Q:\work', 'UNTOLD'),
    (r'Q:\work', r'\\?\Volume{0}\work', 'UNTOLD'),
    (r'\\fyqhost\share\work', r'\\wsl$\distro\work', 'HERE_SHARE'),
    (r'Q:\work', r'\\fyqhost\share\work', None)])
def test_the_server_is_the_one_the_path_finally_leads_to(names, typed, final, why):
    names.addresses['fyqhost'] = ['192.0.2.1']
    names.final[typed] = final
    assert inspection.share_check(typed)[0] == (why and getattr(inspection, why))
    assert names.resolved == [typed]


def _interfaces(monkeypatch, mine=(), broken=()):
    """A socket that binds what is in *mine*, fails oddly on *broken* and calls every other
    address not this computer's. Returns what was bound, with its family."""
    bound = []

    class Socket:
        def __init__(self, family, *a):
            self.family = family

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

        def bind(self, address):
            bound.append((self.family, address))
            if address[0] in broken:
                raise OSError(errno.EACCES, 'refused')
            if address[0] not in mine:
                raise OSError(errno.EADDRNOTAVAIL, 'not here')
    monkeypatch.setattr(socket, 'socket', Socket)
    return bound


V4, V6 = socket.AF_INET, socket.AF_INET6


@pytest.mark.parametrize('addresses, mine, broken, why, bound', [
    (['192.0.2.1', '192.0.2.2', '192.0.2.3'], ['192.0.2.3'], [], 'HERE_SHARE',
     [(V4, ('192.0.2.1', 0)), (V4, ('192.0.2.2', 0)), (V4, ('192.0.2.3', 0))]),
    (['2001:db8::7'], ['2001:db8::7'], [], 'HERE_SHARE', [(V6, ('2001:db8::7', 0, 0, 0))]),
    (['2001:db8::8'], [], [], None, [(V6, ('2001:db8::8', 0, 0, 0))]),
    (['::ffff:192.0.2.7'], ['192.0.2.7'], [], 'HERE_SHARE', [(V4, ('192.0.2.7', 0))]),
    (['192.0.2.1', '192.0.2.2', '192.0.2.3'], ['192.0.2.3'], ['192.0.2.2'], 'UNTOLD',
     [(V4, ('192.0.2.1', 0)), (V4, ('192.0.2.2', 0))])],
    ids=['only-the-last', 'v6-mine', 'v6-elsewhere', 'v4-mapped', 'error-in-the-middle'])
def test_every_address_of_a_name_is_asked(names, monkeypatch, addresses, mine, broken, why,
                                          bound):
    got = _interfaces(monkeypatch, mine, broken)
    names.addresses['fyqhost'] = addresses
    assert inspection.share_check('//fyqhost/share/work')[0] == (why and getattr(inspection, why))
    # a path that is not refused has its server asked twice: as typed, and where it leads
    assert got == bound * (1 if why else 2)


@pytest.mark.parametrize('identity, why', [
    (SimpleNamespace(st_dev=1, st_ino=0), 'NO_ID'),
    (FileNotFoundError('no such folder'), 'NO_FOLDER'),
    (PermissionError('not allowed in'), 'NO_FOLDER')], ids=['zero', 'missing', 'unopenable'])
def test_a_folder_that_gives_no_identity_is_refused_in_its_own_words(names, identity, why):
    names.addresses['fyqhost'] = ['192.0.2.1']
    names.identity = identity
    assert inspection.share_check('//fyqhost/share/work') == [getattr(inspection, why), None]
