"""Inventory row 31 (Q496): an `admin` device, also a paired one, adds a folder to an existing
project. Creation's checks apply; from another device a network or device path is refused
before anything looks at it. Every folder is made here; a `.git` directory is all a repository needs."""
import builtins
import os
from types import SimpleNamespace

import pytest

from archeus.api import auth
from archeus.core.application import world
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.core.verification import evidence
from archeus.core.world import inspection
from archeus.infra import folders
from v1.judge.http import TempCore, request

TUNNEL = 'archeus.example.test'

pytestmark = pytest.mark.usefixtures('tool_homes')


@pytest.fixture
def core(archeus_home):
    c = TempCore(archeus_home, remote_hosts=(TUNNEL,)).start()
    yield c
    c.stop()


def _repo(path):
    (path / '.git').mkdir(parents=True)
    return str(path)


def _key():
    return ids.new_ulid()


def _project(core, *roots, name='one'):
    r = core.http('POST', '/v1/projects', body={'name': name, 'root_paths': list(roots),
                                                'idempotency_key': _key()})
    assert r.status == 200, r.body
    return r.json()['project']


def _add(core, project, path, version=None, key=None, **kw):
    return core.http('POST', '/v1/projects/%s/folders' % project['id'], body={
        'path': path, 'expected_version': project['version'] if version is None else version,
        'idempotency_key': key or _key()}, **kw)


def _read(core, project):
    return core.http('GET', '/v1/projects/%s' % project['id']).json()


def _refused(core, project, path, why, status=400):
    before = _read(core, project)
    r = _add(core, project, path)
    assert r.status == status, r.body
    assert why in r.json()['detail']['why'], r.body
    assert _read(core, project) == before


def _events(core, kind):
    got = core.http('GET', '/v1/events?after=0&limit=500').json()['events']
    return [e for e in got if e['type'] == kind]


def test_a_folder_goes_last_and_its_repositories_are_registered(core, tmp_path):
    a, b = _repo(tmp_path / 'b-first'), _repo(tmp_path / 'a-second')
    _repo(tmp_path / 'a-second' / 'sub')
    project = _project(core, a)
    r = _add(core, project, b)
    assert r.status == 200, r.body
    assert r.json()['project']['root_paths'] == [a, b]
    assert r.json()['project']['version'] == project['version'] + 1
    got = [x['path'] for x in r.json()['repositories']]
    assert got == [b, os.path.join(b, 'sub')]
    assert sorted(x['path'] for x in _read(core, project)['repositories']) == sorted([a] + got)
    added, = _events(core, 'project.folder_added')
    # not on the owner's list of unscrubbed leaves, so a home in the path is replaced on read
    assert added['payload']['path'].endswith(os.sep + 'a-second')
    assert added['payload']['repositories'] == 2
    assert added['subject'] == {'kind': 'project', 'id': project['id']}
    assert [e['payload']['path'] for e in _events(core, 'repository.registered')] == [a] + got


def test_a_repeated_key_adds_once_and_a_stale_version_adds_nothing(core, tmp_path):
    project = _project(core, _repo(tmp_path / 'a'))
    b, key = _repo(tmp_path / 'b'), _key()
    one, two = _add(core, project, b, key=key), _add(core, project, b, key=key)
    assert (one.status, two.status) == (200, 200), two.body
    assert one.json() == two.json()
    assert len(_events(core, 'project.folder_added')) == 1
    r = _add(core, project, _repo(tmp_path / 'c'))          # the version before b
    assert (r.status, r.json()['error']) == (409, 'version_conflict'), r.body
    assert len(_read(core, project)['root_paths']) == 2


def test_a_folder_that_overlaps_the_project_is_refused(core, tmp_path):
    a = _repo(tmp_path / 'top' / 'a')
    _repo(tmp_path / 'top' / 'a' / 'inner')
    project = _project(core, a)
    _refused(core, project, a, 'already in this project')
    _refused(core, project, a.upper() if os.name == 'nt' else a + os.sep, 'already in this project')
    _refused(core, project, os.path.join(a, 'inner'), 'inside a folder of this project')
    _refused(core, project, str(tmp_path / 'top'), 'contains a folder of this project')


def test_a_refusal_names_the_path_as_a_person_writes_it(core, tmp_path):
    theirs = _repo(tmp_path / 'theirs')
    _project(core, theirs, name='two')
    project = _project(core, _repo(tmp_path / 'a'))
    (tmp_path / 'plain').mkdir()
    for path, starts, ends, status in (
            (str(tmp_path / 'missing'), '', 'missing is not a folder', 400),
            (str(tmp_path / 'plain'), 'no git repository at or under ', 'plain', 400),
            (theirs, 'repository already registered: ', 'theirs', 409)):
        r = _add(core, project, path)
        why = r.json()['detail']['why']
        assert r.status == status and why.startswith(starts) and why.endswith(ends), why
        assert "'" not in why and os.sep * 2 not in why, why


@pytest.mark.skipif(os.name != 'nt', reason='Windows drops them when it opens a folder')
@pytest.mark.parametrize('tail', ['.', ' '])
def test_a_trailing_dot_or_space_is_not_stored(core, tmp_path, tail):
    a, b = _repo(tmp_path / 'a'), _repo(tmp_path / 'b')
    r = _add(core, _project(core, a), b + tail)
    assert r.status == 200, r.body
    assert r.json()['project']['root_paths'] == [a, b]


@pytest.mark.parametrize('repos, found', [
    (['work/app', 'second'], 'work/app'),            # one below the first folder
    (['second', 'work'], 'work'),                    # the first folder itself
    (['work', 'work/sub', 'second'], 'work'),
    (['work/one', 'work/two', 'second'], None),      # two below it: none is picked
    (['second', 'third'], None),                     # none below it: owner answer 132
    (['elsewhere'], 'elsewhere'),                    # one repository in all, as before
])
def test_commands_come_from_the_first_folders_repository(monkeypatch, tmp_path, repos, found):
    rows_ = [SimpleNamespace(entity=SimpleNamespace(id=name, path=str(tmp_path / name),
                                             removed_at=None))
             for name in repos]

    def where(conn, cls, **eq):
        if cls is entities.Repository:
            return rows_
        return [SimpleNamespace(entity=SimpleNamespace(
            state='COMPLETED', test_commands=[eq['repository_id']], build_commands=[]))]

    monkeypatch.setattr(evidence.rows, 'where', where)
    got = evidence.commands(None, 'p1', str(tmp_path / 'work'))
    assert got == (((found,), ()) if found else ((), ()))


def test_what_creation_refuses_is_refused(core, tmp_path, monkeypatch):
    project = _project(core, _repo(tmp_path / 'a'))
    _refused(core, project, 'relative/folder', 'Type a whole path')
    _refused(core, project, '', 'Type a whole path')
    _refused(core, project, str(tmp_path / 'a\nb'), 'control character')
    _refused(core, project, str(tmp_path / 'missing'), 'is not a folder')
    (tmp_path / 'file').write_text('x')
    _refused(core, project, str(tmp_path / 'file'), 'is not a folder')
    (tmp_path / 'plain').mkdir()
    _refused(core, project, str(tmp_path / 'plain'), 'no git repository')
    monkeypatch.setattr(world, 'MAX_ROOTS', 1)
    _refused(core, project, _repo(tmp_path / 'b'), 'at most 1 root paths')


@pytest.mark.skipif(os.name != 'nt', reason='a drive is Windows')
def test_a_path_with_no_drive_is_refused(core, tmp_path):
    _refused(core, _project(core, _repo(tmp_path / 'a')), '\\no\\drive', 'Type a whole path')


def test_another_projects_folder_is_treated_as_creation_treats_it(core, tmp_path):
    theirs = _repo(tmp_path / 'theirs')
    (tmp_path / 'theirs' / 'plain').mkdir()
    _project(core, theirs, name='two')
    project = _project(core, _repo(tmp_path / 'a'))
    _refused(core, project, theirs, 'repository already registered', status=409)
    _refused(core, project, str(tmp_path / 'theirs' / 'plain'), 'no git repository')
    # a repository made inside another project's folder since: creation takes it
    assert _add(core, project, _repo(tmp_path / 'theirs' / 'later')).status == 200


def test_an_archived_project_takes_no_folder(core, tmp_path):
    a = _repo(tmp_path / 'a')
    actor = core.core.system
    pid = ids.new_id('project')
    def archived(tx):
        tx.insert(entities.Project(id=pid, workspace_id=ids.GLOBAL_WORKSPACE, name='old',
                                   root_paths=(a,), state='ARCHIVED'), actor=actor)
        tx.append(new_event('project.created', Ref('project', pid), actor,
                            payload={'name': 'old', 'repositories': 0},
                            workspace=ids.GLOBAL_WORKSPACE, project=pid))
    core.core.db.writer.execute(archived)
    _refused(core, {'id': pid, 'version': 1}, _repo(tmp_path / 'b'), 'archived')


@pytest.mark.parametrize('path', [
    r'\\fyqhost\share', '//fyqhost/share', r'\\?\UNC\fyqhost\share', r'\\.\fyqhost',
    r'\??\UNC\fyqhost\share'])
def test_from_another_device_a_network_or_device_path_is_refused_before_anything_looks(
        core, tmp_path, monkeypatch, path):
    project = _project(core, _repo(tmp_path / 'a'))
    # this computer may name a network folder (Q511, fyq1819); another device may not
    mint = core.core.api.pairing.mint
    monkeypatch.setattr(core.core.api.pairing, 'mint',
                        lambda grant: mint(dict(grant, scopes=list(auth.SCOPES))))
    token = _paired(core, auth.PAIR_SCOPES)
    looked = []

    def guard(owner, name):
        real = getattr(owner, name)

        def stand_in(p, *a, **k):
            if 'fyqhost' in str(p):
                looked.append((name, p))
                raise OSError('not looked at in a test')
            return real(p, *a, **k)
        monkeypatch.setattr(owner, name, stand_in)

    for owner, names in ((os, ('stat', 'lstat', 'scandir', 'listdir', 'readlink')),
                         (os.path, ('realpath', 'isdir', 'exists', 'abspath')),
                         (builtins, ('open',)), (folders, ('_remote',)),
                         (inspection, ('portable_key', 'discover'))):
        for name in names:
            guard(owner, name)

    def no_process(*a):             # a look would be made from a process of its own
        looked.append(a)
        raise OSError('not started in a test')
    monkeypatch.setattr(inspection, 'apart', no_process)
    r = _add(core, project, path, token=token, headers={'Host': TUNNEL})
    monkeypatch.undo()
    assert looked == []
    # a folder inside a share asks the PIN (Q522); a device, or a share with no folder, never
    if folders.refused_here(path) is None:
        assert r.status == 422 and 'step-up' in r.json()['detail']['reason'], r.body
    else:
        assert r.status == 400 and r.json()['detail']['why'] == folders.NETWORK, r.body


def _paired(core, scopes):
    code = core.http('POST', '/v1/devices/pair/start', body={'scopes': list(scopes)})
    assert code.status == 200, code.body
    r = request(core.base_url, 'POST', '/v1/devices/pair/redeem',
                body={'code': code.json()['code'], 'platform': 'web', 'pin': '482913'})
    return r.json()['token']


def test_a_paired_admin_device_may_add_through_the_remote_host(core, tmp_path):
    project = _project(core, _repo(tmp_path / 'a'))
    token = _paired(core, auth.SCOPES)
    r = _add(core, project, _repo(tmp_path / 'b'), token=token)
    assert (r.status, r.json()['error']) == (403, 'remote_host_required'), r.body
    r = _add(core, project, str(tmp_path / 'b'), token=token, headers={'Host': TUNNEL})
    assert r.status == 200, r.body


def test_a_control_device_may_not(core, tmp_path):
    project = _project(core, _repo(tmp_path / 'a'))
    token = _paired(core, auth.PAIR_SCOPES)
    r = _add(core, project, _repo(tmp_path / 'b'), token=token, headers={'Host': TUNNEL})
    assert (r.status, r.json()['error']) == (403, 'scope_required'), r.body
    assert len(_read(core, project)['root_paths']) == 1


def test_only_a_user_device_adds_a_folder(core, tmp_path):
    project = _project(core, _repo(tmp_path / 'a'))
    fut = core.core.db.writer.submit(world.add_folder, {
        'project_id': project['id'], 'path': _repo(tmp_path / 'b'), 'expected_version': 1,
        'actor': core.core.system})
    with pytest.raises(Exception, match='only a user device'):
        fut.result(30)
