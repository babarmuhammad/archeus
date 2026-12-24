"""Inventory row 31: take a folder out of a project, and choose its first folder. The
folder's repositories keep their rows, marked `removed_at`; nothing on disk is touched.
Every folder is a temporary one; a `.git` with a HEAD is all a repository needs."""
import os
import time

import pytest

from archeus.api import auth
from archeus.core.application import attention, graph
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.core.verification import evidence
from archeus.infra.db import rows
from v1.judge.http import TempCore, request


@pytest.fixture
def core(archeus_home):
    c = TempCore(archeus_home).start()
    yield c
    c.stop()


def _repo(path, head='a', test=False):
    (path / '.git').mkdir(parents=True, exist_ok=True)
    (path / '.git' / 'HEAD').write_text(head * 40)
    if test:
        (path / 'package.json').write_text('{"scripts": {"test": "node t.js"}}')
    return str(path)


def _key():
    return ids.new_ulid()


def _project(core, *roots, name='one'):
    r = core.http('POST', '/v1/projects', body={'name': name, 'root_paths': list(roots),
                                                'idempotency_key': _key()})
    assert r.status == 200, r.body
    return r.json()['project']


def _read(core, project):
    return core.http('GET', '/v1/projects/%s' % project['id']).json()


def _call(core, verb, project, path, version=None, key=None, **kw):
    return core.http('POST', '/v1/projects/%s/folders%s' % (project['id'], verb), body={
        'path': path, 'expected_version': _read(core, project)['version']
        if version is None else version, 'idempotency_key': key or _key()}, **kw)


def _add(core, project, path):
    r = _call(core, '', project, path)
    assert r.status == 200, r.body
    return r.json()


def _remove(core, project, path, **kw):
    return _call(core, '/remove', project, path, **kw)


def _first(core, project, path, **kw):
    return _call(core, '/first', project, path, **kw)


def _events(core, kind):
    got = core.http('GET', '/v1/events?after=0&limit=1000').json()['events']
    return [e for e in got if e['type'] == kind]


def _paths(core, project):
    return sorted(r['path'] for r in _read(core, project)['repositories'])


def _wait(ok, what):
    end = time.monotonic() + 30
    while not ok():
        assert time.monotonic() < end, what
        time.sleep(0.05)


def _state(core, project, path):
    return next(r['architecture_state'] for r in _read(core, project)['repositories']
                if r['path'] == path)


def _inspected(core, project, *paths):
    core.core.world.wake()
    for p in paths:
        _wait(lambda p=p: _state(core, project, p) == 'CONSISTENT', p + ' is not assessed')


def _missions(core, project, *titles_and_folders):
    """A mission per (title, folder worked in or None), recorded as Core keeps one."""
    actor = core.core.system

    def seed(tx):
        for title, folder in titles_and_folders:
            mid, pid, tid = (ids.new_id(k) for k in ('mission', 'plan', 'task'))
            tx.insert(entities.Mission(id=mid, workspace_id=ids.GLOBAL_WORKSPACE,
                                       project_id=project['id'], title=title, objective='o',
                                       state='EXECUTING'), actor=actor)
            if folder:
                tx.insert(entities.Plan(id=pid, mission_id=mid, state='APPROVED'), actor=actor)
                tx.insert(entities.Task(id=tid, plan_id=pid, mission_id=mid, key='t', title='T',
                                        kind='code_change', state='RUNNING', max_attempts=2),
                          actor=actor)
                tx.insert(entities.Execution(id=ids.new_id('execution'), task_id=tid,
                                             mission_id=mid, plan_id=pid, attempt=1,
                                             state='PAUSED', workdir=folder), actor=actor)
            tx.append(new_event('mission.updated', Ref('mission', mid), actor, payload={},
                                workspace=ids.GLOBAL_WORKSPACE, project=project['id']))
    core.core.db.writer.execute(seed)


def _learned(core, project, repository_id):
    """A knowledge item read from the repository's inspection."""
    actor, kid = core.core.system, ids.new_id('knowledge_item')
    iid = core.http('GET', '/v1/repositories/%s/inspections'
                    % repository_id).json()['inspections'][0]['id']

    def seed(tx):
        tx.insert(entities.KnowledgeItem(
            id=kid, workspace_id=ids.GLOBAL_WORKSPACE, project_id=project['id'], type='FACT',
            title='t', origin='explicit', source_ref=Ref('repository_inspection', iid)),
            actor=actor)
        tx.append(new_event('knowledge_item.created', Ref('knowledge_item', kid), actor,
                            payload={'type': 'FACT', 'kind': None},
                            workspace=ids.GLOBAL_WORKSPACE, project=project['id']))
    core.core.db.writer.execute(seed)
    return kid


def _in_context(core, project, path):
    r = core.http('POST', '/v1/context/preview',
                  body={'subject': {'kind': 'project', 'id': project['id']}})
    assert r.status == 200, r.body
    return any(path in i['reason'] for i in r.json()['items'])


def _row(core, repository_id):
    with core.core.db.read() as conn:
        return rows.get(conn, entities.Repository, repository_id).entity


def _id(core, project, path):
    return next(r['id'] for r in _read(core, project)['repositories'] if r['path'] == path)


def test_a_removed_folder_is_no_longer_watched_listed_or_used(core, tmp_path):
    a, b = _repo(tmp_path / 'a'), _repo(tmp_path / 'b', test=True)
    project = _project(core, a)
    _add(core, project, b)
    _inspected(core, project, a, b)
    rid = _id(core, project, b)
    with core.core.db.read() as conn:
        assert evidence.commands(conn, project['id'], b)[0]
    # what was learned there, and a mission of the project
    r = core.http('POST', '/v1/missions', body={'title': 'Old work', 'objective': 'o',
                                                'project_id': project['id'],
                                                'idempotency_key': _key()})
    assert r.status == 200, r.body
    mid = r.json()['id']
    learned = _learned(core, project, rid)
    assert _in_context(core, project, b)
    version = _read(core, project)['version']
    key = _key()
    one = _remove(core, project, b, version=version, key=key)
    assert one.status == 200, one.body
    assert one.json()['root_paths'] == [a]
    assert _remove(core, project, b, version=version, key=key).json() == one.json()
    event, = _events(core, 'project.folder_removed')
    assert event['payload']['repositories'] == 1
    assert os.path.isfile(os.path.join(b, 'package.json'))
    assert _row(core, rid).removed_at
    assert _paths(core, project) == [a]
    assert not _in_context(core, project, b)
    listed, = core.http('GET', '/v1/projects').json()['projects']
    assert [r['path'] for r in listed['repositories']] == [a]
    status = core.http('GET', '/v1/status').json()
    assert [r['path'] for r in status['projects'][0]['repositories']] == [a]
    with core.core.db.read() as conn:
        assert evidence.commands(conn, project['id'], b) == ((), ())
        assert graph._counts(conn, project['id'])['repositories'] == 1
        assert [r.entity.path for _k, r in graph._holders(conn, 'project', project['id'])
                if _k == 'repository'] == [a]
        assert not [i for i in attention.attention(conn)['items'] if i['ref']['id'] == rid]
    # a new commit there is nobody's business now
    seen = len(core.http('GET', '/v1/repositories/%s/inspections' % rid).json()['inspections'])
    _repo(tmp_path / 'b', head='b')
    assert core.core.world.world.pending() == 0
    core.core.world.world.pass_once()
    # what names it still opens
    got = core.http('GET', '/v1/repositories/%s/inspections' % rid)
    assert got.status == 200 and len(got.json()['inspections']) == seen
    assert core.http('GET', '/v1/repositories/%s/graph' % rid).status == 200
    for path in ('/v1/knowledge/%s' % learned, '/v1/missions/%s' % mid):
        r = core.http('GET', path)
        assert r.status == 200, (path, r.body)
    assert core.http('GET', '/v1/repositories/%s/worktrees' % rid).status == 404
    r = core.http('POST', '/v1/repositories/%s/worktrees/review' % rid, body={
        'tree': '0' * 24, 'of': 'working', 'idempotency_key': _key()})
    assert r.status == 404, r.body


@pytest.mark.parametrize('same', [True, False])
def test_adding_the_folder_again_revives_the_same_row(core, tmp_path, same):
    a, b = _repo(tmp_path / 'a'), _repo(tmp_path / 'b')
    project = _project(core, a)
    _add(core, project, b)
    _inspected(core, project, b)
    rid = _id(core, project, b)
    seen = len(core.http('GET', '/v1/repositories/%s/inspections' % rid).json()['inspections'])
    assert _remove(core, project, b).status == 200
    into = project if same else _project(core, _repo(tmp_path / 'c'), name='two')
    if not same:
        # a constraint of the new project: the old assessment must not stand, nor spin
        r = core.http('POST', '/v1/projects/%s/constraints' % into['id'],
                      body={'statement': 'no globals', 'idempotency_key': _key()})
        assert r.status == 200, r.body
    out = _add(core, into, b)
    assert [r['id'] for r in out['repositories']] == [rid]
    row = _row(core, rid)
    assert (row.project_id, row.removed_at) == (into['id'], None)
    _inspected(core, into, b)
    _wait(lambda: core.core.world.world.pending() == 0, 'the world worker keeps working')
    # the same revision: the stored inspection counts, nothing is walked again
    got = core.http('GET', '/v1/repositories/%s/inspections' % rid).json()['inspections']
    assert len(got) == seen


def test_creating_a_project_revives_the_row_too(core, tmp_path):
    a, b = _repo(tmp_path / 'a'), _repo(tmp_path / 'b')
    project = _project(core, a)
    _add(core, project, b)
    rid = _id(core, project, b)
    assert _remove(core, project, b).status == 200
    two = _project(core, b, name='two')
    assert _id(core, two, b) == rid


def test_a_repository_another_folder_still_covers_stays(core, tmp_path):
    top = tmp_path / 'top'
    inner, side = _repo(top / 'a'), _repo(top / 'side')
    project = _project(core, inner, str(top))       # only creation lets folders overlap
    r = _remove(core, project, str(top))
    assert r.status == 200, r.body
    assert _paths(core, project) == [inner]
    # `side` went with `top`, so it is free again
    assert _paths(core, _project(core, side, name='two')) == [side]


def test_the_first_folder_and_an_unknown_one_are_refused(core, tmp_path):
    a, b = _repo(tmp_path / 'a'), _repo(tmp_path / 'b')
    project = _project(core, a, b)
    for path, why in ((a, 'first'), (str(tmp_path / 'c'), 'not a folder of this project')):
        r = _remove(core, project, path)
        assert r.status == 400 and why in r.json()['detail']['why'], r.body
    r = _first(core, project, a)
    assert r.status == 400 and 'already' in r.json()['detail']['why'], r.body
    assert _read(core, project)['root_paths'] == [a, b]


def test_a_folder_gone_from_disk_can_still_be_removed(core, tmp_path):
    a, b = _repo(tmp_path / 'a'), _repo(tmp_path / 'b')
    project = _project(core, a, b)
    os.rename(b, str(tmp_path / 'gone'))
    assert _remove(core, project, b).status == 200
    assert _paths(core, project) == [a]


def test_the_chosen_folder_moves_to_the_front_and_the_others_keep_their_order(core, tmp_path):
    a, b, c = (_repo(tmp_path / n) for n in 'abc')
    project = _project(core, a, b, c)
    version, key = _read(core, project)['version'], _key()
    one = _first(core, project, c, version=version, key=key)
    assert one.status == 200, one.body
    assert one.json()['root_paths'] == [c, a, b]
    assert _first(core, project, c, version=version, key=key).json() == one.json()
    event, = _events(core, 'project.first_folder_changed')
    assert event['subject'] == {'kind': 'project', 'id': project['id']}
    r = _first(core, project, b, version=version)
    assert (r.status, r.json()['error']) == (409, 'version_conflict'), r.body
    r = _remove(core, project, b, version=version)
    assert (r.status, r.json()['error']) == (409, 'version_conflict'), r.body
    assert _read(core, project)['root_paths'] == [c, a, b]


def test_a_mission_that_has_not_ended_holds_the_first_folder(core, tmp_path):
    a, b = _repo(tmp_path / 'a'), _repo(tmp_path / 'b')
    project = _project(core, a, b)
    _missions(core, project, ('Fix the parser', None))
    r = _first(core, project, b)
    assert r.status == 409 and 'Fix the parser' in r.json()['detail']['why'], r.body
    assert _read(core, project)['root_paths'] == [a, b]
    # it works in the first folder, so the other one is free
    assert _remove(core, project, b).status == 200


def test_a_mission_working_in_the_folder_holds_it(core, tmp_path):
    a, b = _repo(tmp_path / 'a'), _repo(tmp_path / 'b')
    project = _project(core, a, b)
    _missions(core, project, ('Port the tool', b))
    r = _remove(core, project, b)
    assert r.status == 409 and 'Port the tool' in r.json()['detail']['why'], r.body
    assert _read(core, project)['root_paths'] == [a, b]


@pytest.mark.parametrize('verb', ['/remove', '/first'])
def test_a_control_device_may_not(core, tmp_path, verb):
    a, b = _repo(tmp_path / 'a'), _repo(tmp_path / 'b')
    project = _project(core, a, b)
    code = core.http('POST', '/v1/devices/pair/start', body={'scopes': list(auth.PAIR_SCOPES)})
    token = request(core.base_url, 'POST', '/v1/devices/pair/redeem',
                    body={'code': code.json()['code'], 'platform': 'web'}).json()['token']
    r = _call(core, verb, project, b, version=project['version'], token=token)
    assert (r.status, r.json()['error']) == (403, 'scope_required'), r.body
    assert _read(core, project)['root_paths'] == [a, b]
