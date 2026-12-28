"""fyq1836 (Q522): a paired admin device adds a network folder to a project once its PIN is
given, and nothing looks at the folder before that.

Nothing here reaches the network. Every file call that is given a network path raises and is
recorded, and the process that would look at a folder is replaced: it answers from here and
records what it was asked."""
import base64
import builtins
import os
import pickle
import subprocess

import pytest

from archeus.api import auth, routes
from archeus.core.application import resources, world
from archeus.core.domain import entities, ids
from archeus.core.domain.values import Ref
from archeus.core.world import inspection, worker
from archeus.infra import folders
from archeus.infra.db import rows
from v1.judge.http import TempCore, request

TUNNEL = 'archeus.example.test'
PIN = '482913'
SAYS = 'Windows signs in to the server this path names.'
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

    def apart(self, what, arg, seconds):
        if what == 'search':
            self.looks.append(('search', list(arg)))
            return {'found': [[r, 'repo', r.casefold()] for r in arg]}
        assert what == 'call', what
        fn, args = pickle.loads(base64.b64decode(arg))
        self.looks.append((fn.__name__, args[0]))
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
    assert net.looked() == [('same_files', stored), ('search', [stored])]
    again = _add(net.core, project, path, key=key, **phone)
    assert again.status == 200 and again.json() == r.json(), again.body
    assert len(net.looked()) == 2
    # it is in the project now: said before the PIN is asked for
    r = _add(net.core, r.json()['project'], path, **phone)
    assert 'already in this project' in r.json()['detail']['why'], r.body
    assert len(net.looked()) == 2 and net.touched == []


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
    assert [k for k, _ in net.looked()] == ['same_files']       # and nothing in it is read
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
