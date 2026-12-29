"""P22 (inventory row 2, Q469): deleting a session removes the harness's one
conversation file and hides Archeus's record. It cannot be undone, so every
refusal below is asserted with the files still there."""

import json
import os
import shutil
import stat
import subprocess
import sys
import time

import pytest

from archeus.core.application import sessions as S
from archeus.core.application.world import Conflict
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.core.sessions.service import SessionService
from archeus.harnesses.sessions import ClaudeCodeSessions, FakeSessions, PiSessions
from archeus.infra.db import Database
from claude_sessions import config, harnesses, paths

from v1.integration.test_execution_http import _observe_token, _post
from v1.integration.test_sessions_http import _register, core  # noqa: F401

SAID = 'the words that were said'


def _file(s):
    return FakeSessions(s['harness_id']).path(s['provider_session_ref'])


def _get(tc, sid):
    return tc.http('GET', '/v1/sessions/%s' % sid).json()


def _closed(tc, tmp_path, **kw):
    s = _register(tc, tmp_path, **kw)
    assert _post(tc, '/v1/sessions/%s/close' % s['id']).status == 200
    return _get(tc, s['id'])


def _later(service):
    service.clock = lambda: time.time() + 600       # the file was last written long ago


def _delete(tc, s, token=None, later=True, **body):
    if later:
        _later(tc.core.sessions)
    else:
        tc.core.sessions.clock = time.time
    body.setdefault('expected_version', s['version'])
    return _post(tc, '/v1/sessions/%s/delete' % s['id'], body, token=token)


def _listed(tc):
    return [x['id'] for x in tc.http('GET', '/v1/sessions').json()['sessions']]


def _token(tc, scopes):
    code = tc.http('POST', '/v1/devices/launch/code', body={'scopes': scopes}).json()['code']
    return tc.http('POST', '/v1/devices/launch/redeem',
                   body={'code': code, 'platform': 'web'}).json()['token']


def test_delete_removes_that_file_only_and_the_event_holds_no_text_or_path(core, tmp_path):
    s = _closed(core, tmp_path, turns=(('user', SAID),))
    other = _register(core, tmp_path)
    got = _delete(core, s)
    assert got.status == 200 and got.json()['deleted_at'], got.body
    assert not os.path.exists(_file(s)) and os.path.isfile(_file(other))
    assert _listed(core) == [other['id']]
    assert _get(core, s['id'])['deleted_at']
    events = [e for e in core.client().events(0) if e['type'].startswith('session.delete')]
    assert [(e['type'], e['subject']['id']) for e in events] == [
        ('session.delete_requested', s['id']), ('session.deleted', s['id'])]
    said = json.dumps([e['payload'] for e in events])
    assert SAID not in said and s['provider_session_ref'] not in said
    assert str(tmp_path.name) not in said
    assert _delete(core, s).status == 200                       # asked twice: still deleted
    for path, body in (('resume', {'request_id': 'r'}), ('rename', {'title': 't'}),
                       ('handoff', {'request_id': 'h', 'harness_id': 'fake_b'})):
        assert _post(core, '/v1/sessions/%s/%s' % (s['id'], path), body).status == 409, path


def test_delete_is_refused_without_the_version_seen_and_while_open(core, tmp_path):
    s = _closed(core, tmp_path)
    path = '/v1/sessions/%s/delete' % s['id']
    assert _post(core, path, {}).status == 400
    assert _post(core, path, {'expected_version': None}).status == 400
    assert _delete(core, s, path=_file(s)).status == 400        # never a path from the request
    got = _delete(core, s, expected_version=s['version'] - 1)
    assert got.status == 409 and got.json()['error'] == 'version_conflict', got.body
    open_ = _get(core, _register(core, tmp_path)['id'])
    got = _delete(core, open_)
    assert got.status == 409 and 'open' in got.json()['detail']['why'], got.body
    assert os.path.isfile(_file(s)) and os.path.isfile(_file(open_))
    assert len(_listed(core)) == 2


def test_delete_needs_admin(core, tmp_path):
    s = _closed(core, tmp_path)
    for token in (_observe_token(core), _token(core, ['observe', 'control', 'approve'])):
        got = _delete(core, s, token=token)
        assert got.status == 403 and got.json()['detail']['scope'] == 'admin', got.body
    assert os.path.isfile(_file(s))


@pytest.mark.parametrize('closed', [False, True])
def test_another_record_of_the_same_conversation_keeps_the_file(core, tmp_path, closed):
    s = _closed(core, tmp_path)
    # where file names are case-sensitive the upper-case name needs its own file
    FakeSessions('fake_a').write(s['provider_session_ref'].upper(), [('user', 'x')])
    again = _post(core, '/v1/sessions', {'harness_id': 'fake_a', 'cwd': str(tmp_path),
                                         'provider_session_ref': s['provider_session_ref'].upper()})
    assert again.status == 200, again.body
    other = again.json()['id']
    if closed:
        assert _post(core, '/v1/sessions/%s/close' % other).status == 200
    got = _delete(core, s)
    assert got.status == 200 and got.json()['only_entry'], got.body
    assert os.path.isfile(_file(s)) and _listed(core) == [other]


def test_a_file_written_a_moment_ago_is_kept_and_one_that_came_back_is_deleted_again(core,
                                                                                    tmp_path):
    s = _closed(core, tmp_path)
    got = _delete(core, s, later=False)
    assert got.status == 409 and 'terminal' in got.json()['detail']['why'], got.body
    s = _get(core, s['id'])
    assert os.path.isfile(_file(s)) and s['deleted_at'] is None
    assert _delete(core, s).status == 200 and not os.path.exists(_file(s))
    FakeSessions('fake_a').write(s['provider_session_ref'], [('user', 'still running')])
    s = _get(core, s['id'])
    assert _delete(core, s, later=False).status == 409 and os.path.isfile(_file(s))
    s = _get(core, s['id'])
    got = _delete(core, s)
    assert got.status == 200 and got.json()['deleted_at'] and not os.path.exists(_file(s)), got.body


@pytest.mark.parametrize('removed', [True, False])
def test_a_result_that_was_not_written_does_not_lock_the_session(core, tmp_path, monkeypatch,
                                                                 removed):
    s = _closed(core, tmp_path)
    svc = core.core.sessions
    real = svc._do

    def busy(command, actor, key=None, **kw):
        if command is S.settle_delete:
            raise RuntimeError('the writer is busy')
        return real(command, actor, key, **kw)

    with monkeypatch.context() as patched:      # not undo(): that drops the temporary homes too
        patched.setattr(svc, '_do', busy)
        if not removed:
            patched.setattr(os, 'remove', lambda p: (_ for _ in ()).throw(OSError('in use')))
        assert _delete(core, s).status >= 500
    stuck = _get(core, s['id'])
    assert stuck['deleting_at']
    got = _delete(core, stuck)
    assert got.status == 200 and got.json()['deleted_at'], got.body
    assert not os.path.exists(_file(s))


def test_a_delete_running_now_is_not_taken_over(core, tmp_path):
    s = _closed(core, tmp_path)
    core.core.db.writer.execute(S.request_delete, {
        'actor': Ref('user_device', ids.new_id('principal')), 'session_id': s['id'],
        'expected_version': s['version']})
    core.core.sessions._deleting = {s['id']}
    got = _delete(core, _get(core, s['id']))
    assert got.status == 409 and os.path.isfile(_file(s)), got.body


def test_one_session_that_cannot_be_settled_does_not_stop_the_others(core, tmp_path, monkeypatch):
    svc, both = core.core.sessions, []
    for _n in range(2):
        s = _closed(core, tmp_path)
        core.core.db.writer.execute(S.request_delete, {
            'actor': Ref('user_device', ids.new_id('principal')), 'session_id': s['id'],
            'expected_version': s['version']})
        both.append(s['id'])
    real = svc._do

    def one_fails(command, actor, key=None, **kw):
        if command is S.settle_delete and kw['session_id'] == both[0]:
            raise RuntimeError('this row cannot be written')
        return real(command, actor, key, **kw)
    monkeypatch.setattr(svc, '_do', one_fails)
    svc.sweep()
    assert _get(core, both[0])['deleting_at'] and not _get(core, both[1])['deleting_at']


def test_a_deleted_session_does_not_reappear(core, tmp_path):
    s = _register(core, tmp_path)
    system = Ref('system', ids.new_id('principal'))
    run = core.core.db.writer.execute
    run(S.vanished, {'actor': system, 'session_id': s['id'], 'reason': 'gone'})
    assert _delete(core, _get(core, s['id'])).status == 200
    run(S.reappeared, {'actor': system, 'session_id': s['id']})
    assert _get(core, s['id'])['state'] == 'LOST'


def test_the_graph_leaves_a_deleted_session_out_unless_a_mission_refers_to_it(core, tmp_path):
    subprocess.run(['git', 'init', '-q', str(tmp_path)], check=True)
    pid = _post(core, '/v1/projects', {'name': 'P', 'root_paths': [str(tmp_path)]})
    assert pid.status == 200, pid.body
    pid = pid.json()['project']['id']
    mid = _post(core, '/v1/missions', {'title': 'Uses it', 'objective': 'o',
                                       'project_id': pid}).json()['id']
    made = []
    for _ in range(2):
        ref = 'ref-' + ids.new_ulid()
        FakeSessions('fake_a').write(ref, [('user', 'x')])
        made.append(_post(core, '/v1/sessions', {
            'harness_id': 'fake_a', 'cwd': str(tmp_path), 'project_id': pid,
            'provider_session_ref': ref}).json()['id'])
    lone, used = made
    assert _post(core, '/v1/sessions/%s/link' % used, {'mission_id': mid}).status == 200
    for sid in made:
        assert _post(core, '/v1/sessions/%s/close' % sid).status == 200
        assert _delete(core, _get(core, sid)).status == 200
    nodes = {n['id']: n for n in core.http(
        'GET', '/v1/world/graph?focus=project:%s&depth=2' % pid).json()['nodes']}
    assert lone not in nodes and nodes[used]['label'].endswith('(deleted)'), nodes
    (project,) = [n for n in core.http('GET', '/v1/world/graph').json()['nodes'] if n['id'] == pid]
    assert project['counts']['sessions'] == 1
    assert core.http('GET', '/v1/world/graph?focus=session:%s' % lone).status == 200


def test_the_schema_declares_every_delete_field():
    from archeus.api import schemas
    have = schemas.TYPES['Session']['properties']
    assert {'deleting_at', 'deleted_at', 'delete_error'} <= set(have)


def test_a_file_already_gone_is_not_an_error_and_a_mission_still_opens(core, tmp_path):
    mid = _post(core, '/v1/missions', {'title': 'Uses it', 'objective': 'o'}).json()['id']
    s = _register(core, tmp_path)
    assert _post(core, '/v1/sessions/%s/link' % s['id'], {'mission_id': mid}).status == 200
    assert _post(core, '/v1/sessions/%s/close' % s['id']).status == 200
    s = _get(core, s['id'])
    os.remove(_file(s))
    assert _delete(core, s).status == 200
    assert core.http('GET', '/v1/missions/%s' % mid).status == 200
    assert _get(core, s['id'])['mission_id'] == mid
    (done,) = [e for e in core.client().events(0) if e['type'] == 'session.deleted']
    assert done['payload'] == {'file': 'already_gone'}


@pytest.mark.parametrize('removed', [True, False])
def test_a_crash_between_intent_and_result_is_recorded_at_the_next_start(core, tmp_path, removed):
    s = _closed(core, tmp_path)
    user = Ref('user_device', ids.new_id('principal'))
    core.core.db.writer.execute(S.request_delete, {
        'actor': user, 'session_id': s['id'], 'expected_version': s['version']})
    if removed:
        os.remove(_file(s))
    core.restart()
    got = _get(core, s['id'])
    assert got['deleting_at'] is None
    if removed:
        assert got['deleted_at'] and _listed(core) == []
    else:                                           # the start removes nothing by itself
        assert got['deleted_at'] is None and got['delete_error'] and os.path.isfile(_file(s))
        assert _delete(core, got).status == 200 and not os.path.exists(_file(s))


# ── the command and the real adapters, without a running Core ───────────────

@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude-config'))
    # the default home is read at import: without this a session with no account would
    # resolve into the real one
    monkeypatch.setattr(harnesses, 'home_dir', lambda hid=None: str(tmp_path / 'claude-config'))
    monkeypatch.setattr(config, 'config_dir', str(tmp_path / 'active-config'))
    d = Database.open()
    try:
        yield d
    finally:
        d.close()


USER = Ref('user_device', ids.new_id('principal'))


def _seed(db, *rows):
    def seed(tx, **_):                          # a write names an event, any one here
        for r in rows:
            tx.insert(r, actor=USER)
        first = next(r for r in rows if isinstance(r, entities.Session))
        tx.append(new_event('session.observed', Ref('session', first.id), USER, payload={},
                            workspace=ids.GLOBAL_WORKSPACE))
    db.writer.execute(seed, {})


def _row(cwd, ref, harness='claude_code', **kw):
    return entities.Session(id=ids.new_id('session'), harness_id=harness,
                            workspace_id=ids.GLOBAL_WORKSPACE, cwd=str(cwd), mode='manual',
                            provider_session_ref=ref, state='CLOSED', **kw)


def _service(db):
    service = SessionService(db, system=Ref('system', ids.new_id('principal')), node=None,
                             adapters=[ClaudeCodeSessions(), PiSessions(),
                                       FakeSessions('fake_a')])
    _later(service)
    return service


def _ask(db, row, service=None, version=1):
    return (service or _service(db)).delete(USER, session_id=row.id, expected_version=version)


def _stored(db, row):
    from archeus.infra.db import rows
    with db.read() as conn:
        return rows.get(conn, entities.Session, row.id)


def _account(tmp_path, name, make=True):
    home = tmp_path / name
    if make:
        home.mkdir()
    return entities.Account(id=ids.new_id('account'), harness_id='claude_code', label=name,
                            auth_kind='subscription_oauth', home_ref=str(home), health='AVAILABLE')


def _transcript(tmp_path, cwd, name):
    folder = tmp_path / 'claude-config' / 'projects' / paths.encode_component(str(cwd))
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text('{}', encoding='utf-8')
    return folder / name


def test_the_claude_adapter_removes_the_one_transcript(db, tmp_path):
    cwd = tmp_path / 'work'
    mine, other = (_transcript(tmp_path, cwd, n) for n in ('abc-1.jsonl', 'abc-2.jsonl'))
    side = mine.parent / 'abc-1'
    side.mkdir()
    row = _row(cwd, 'abc-1')
    _seed(db, row)
    assert _ask(db, row)['deleted_at']
    assert not mine.exists() and other.is_file() and side.is_dir()


REF = '0f8b1c2d-3e4f-4a5b-8c6d-7e8f9a0b1c2d'
OTHER_REF = '1f8b1c2d-3e4f-4a5b-8c6d-7e8f9a0b1c2d'


def _sides(transcript):
    """The folder and the name file beside *transcript*, as Claude Code and Archeus leave them."""
    side = transcript.with_suffix('')
    (side / 'subagents').mkdir(parents=True)
    (side / 'subagents' / 'agent-1.jsonl').write_text('{}', encoding='utf-8')
    (side / 'tool-results').mkdir()
    (side / 'tool-results' / 'out.txt').write_text(SAID, encoding='utf-8')
    transcript.with_suffix('.name').write_text('my name', encoding='utf-8')
    return side, transcript.with_suffix('.name')


def test_the_side_folder_and_the_name_file_go_with_the_conversation(db, tmp_path):
    # Q483
    cwd = tmp_path / 'work'
    mine, other = (_transcript(tmp_path, cwd, r + '.jsonl') for r in (REF, OTHER_REF))
    gone, kept = _sides(mine), _sides(other)
    memory = mine.parent / 'memory'
    memory.mkdir()
    row = _row(cwd, REF)
    _seed(db, row)
    assert _ask(db, row)['deleted_at']
    assert not mine.exists() and not any(p.exists() for p in gone)
    assert other.is_file() and all(p.exists() for p in kept) and memory.is_dir()


@pytest.mark.parametrize('ref', ['memory', 'archived', 'abc'])
def test_a_reference_that_is_no_conversation_id_never_takes_a_folder(db, tmp_path, ref):
    cwd = tmp_path / 'work'
    mine = _transcript(tmp_path, cwd, ref + '.jsonl')
    shared = mine.parent / ref
    shared.mkdir()
    (shared / 'note.md').write_text('shared', encoding='utf-8')
    row = _row(cwd, ref)
    _seed(db, row)
    assert _ask(db, row)['deleted_at']
    assert not mine.exists() and (shared / 'note.md').is_file()


def test_a_side_folder_whose_conversation_file_is_gone_is_removed_too(db, tmp_path):
    cwd = tmp_path / 'work'
    mine = _transcript(tmp_path, cwd, REF + '.jsonl')
    sides = _sides(mine)
    mine.unlink()
    row = _row(cwd, REF)
    _seed(db, row)
    assert _ask(db, row)['deleted_at']
    assert not any(p.exists() for p in sides)


def test_a_link_inside_the_side_folder_never_leads_the_delete_outside(db, tmp_path):
    cwd = tmp_path / 'work'
    mine = _transcript(tmp_path, cwd, REF + '.jsonl')
    side, _name = _sides(mine)
    outside = tmp_path / 'outside'
    outside.mkdir()
    (outside / 'precious.txt').write_text('keep', encoding='utf-8')
    _link_folder(side / 'subagents' / 'away', outside)
    row = _row(cwd, REF)
    _seed(db, row)
    assert _ask(db, row)['deleted_at']
    assert not side.exists() and (outside / 'precious.txt').read_text(encoding='utf-8') == 'keep'


def test_a_side_folder_that_is_a_link_deletes_nothing(db, tmp_path):
    cwd = tmp_path / 'work'
    mine = _transcript(tmp_path, cwd, REF + '.jsonl')
    outside = tmp_path / 'outside'
    outside.mkdir()
    (outside / 'precious.txt').write_text('keep', encoding='utf-8')
    _link_folder(mine.with_suffix(''), outside)
    row = _row(cwd, REF)
    _seed(db, row)
    with pytest.raises(Conflict, match='link'):
        _ask(db, row)
    assert mine.is_file() and (outside / 'precious.txt').is_file()


def test_a_subagent_still_writing_keeps_everything(db, tmp_path):
    cwd = tmp_path / 'work'
    mine = _transcript(tmp_path, cwd, REF + '.jsonl')
    side, name = _sides(mine)
    ahead = time.time() + 590                   # the service's clock runs 600 s ahead
    os.utime(side / 'subagents' / 'agent-1.jsonl', (ahead, ahead))
    row = _row(cwd, REF)
    _seed(db, row)
    with pytest.raises(Conflict, match='a moment ago'):
        _ask(db, row)
    assert mine.is_file() and name.is_file() and (side / 'tool-results' / 'out.txt').is_file()


def test_a_removal_that_stops_half_way_says_so_and_can_be_finished(db, tmp_path, monkeypatch):
    cwd = tmp_path / 'work'
    mine = _transcript(tmp_path, cwd, REF + '.jsonl')
    side, _name = _sides(mine)
    row = _row(cwd, REF)
    _seed(db, row)
    real = os.remove
    with monkeypatch.context() as patched:
        patched.setattr(os, 'remove', lambda p, **kw: (_ for _ in ()).throw(OSError('in use'))
                        if str(p).endswith('.jsonl') else real(p, **kw))
        with pytest.raises(Conflict) as e:
            _ask(db, row)
    assert 'nothing was deleted' not in str(e.value) and 'may already be gone' in str(e.value)
    kept = _stored(db, row)
    assert kept.entity.deleted_at is None and 'delete again' in kept.entity.delete_error
    assert mine.is_file()                       # the last to go: what makes it findable
    assert _ask(db, row, version=kept.version)['deleted_at']
    assert not mine.exists() and not side.exists()


def test_a_delete_that_stopped_can_be_finished_at_once(db, tmp_path, monkeypatch):
    # the removal itself changes the folder's time: that is not the conversation being written
    cwd = tmp_path / 'work'
    mine = _transcript(tmp_path, cwd, REF + '.jsonl')
    side, name = _sides(mine)
    old = time.time() - 9999
    for p in (mine, name, side / 'subagents' / 'agent-1.jsonl', side / 'tool-results' / 'out.txt'):
        os.utime(p, (old, old))
    row = _row(cwd, REF)
    _seed(db, row)
    service = _service(db)
    service.clock = time.time
    real = os.remove
    with monkeypatch.context() as patched:
        patched.setattr(os, 'remove', lambda p, **kw: (_ for _ in ()).throw(OSError('in use'))
                        if str(p).endswith('.name') else real(p, **kw))
        patched.setattr(shutil, 'rmtree', lambda p: real(side / 'tool-results' / 'out.txt'))
        with pytest.raises(Conflict):
            _ask(db, row, service)
    assert _ask(db, row, service, version=_stored(db, row).version)['deleted_at']
    assert not side.exists() and not mine.exists()


def test_a_reference_typed_in_upper_case_still_takes_its_side_files(db, tmp_path):
    cwd = tmp_path / 'work'
    mine = _transcript(tmp_path, cwd, REF.upper() + '.jsonl')
    sides = _sides(mine)
    row = _row(cwd, REF.upper())
    _seed(db, row)
    assert _ask(db, row)['deleted_at']
    assert not mine.exists() and not any(p.exists() for p in sides)


@pytest.mark.skipif(sys.platform != 'win32', reason='elsewhere the folder decides, not the file')
@pytest.mark.parametrize('which', ['the conversation', 'a side file'])
def test_a_write_protected_file_stops_the_delete_before_anything_goes(db, tmp_path, which):
    cwd = tmp_path / 'work'
    mine = _transcript(tmp_path, cwd, REF + '.jsonl')
    side, name = _sides(mine)
    held = mine if which == 'the conversation' else side / 'tool-results' / 'out.txt'
    os.chmod(held, stat.S_IREAD)
    row = _row(cwd, REF)
    _seed(db, row)
    try:
        with pytest.raises(Conflict, match='nothing was deleted.*write-protected'):
            _ask(db, row)
        assert mine.is_file() and name.is_file() and held.is_file()
        assert (side / 'subagents' / 'agent-1.jsonl').is_file()
    finally:
        os.chmod(held, stat.S_IREAD | stat.S_IWRITE)


@pytest.mark.parametrize('ref', ['../secret', '..\\secret', 'a/../../secret', 'C:secret',
                                 'abc:stream', '..'])
def test_a_reference_that_is_not_one_plain_name_deletes_nothing(db, tmp_path, ref):
    cwd = tmp_path / 'work'
    kept = _transcript(tmp_path, cwd, 'abc.jsonl')
    secret = kept.parent.parent / 'secret.jsonl'
    secret.write_text('{}', encoding='utf-8')
    row = _row(cwd, ref)
    _seed(db, row)
    with pytest.raises(Conflict):
        _ask(db, row)
    assert secret.is_file() and kept.is_file()


def _link_folder(at, target):
    if sys.platform == 'win32':                 # a junction needs no privilege
        subprocess.run(['cmd', '/c', 'mklink', '/J', str(at), str(target)], check=True,
                       capture_output=True)
    else:
        os.symlink(target, at, target_is_directory=True)


def test_a_project_folder_that_is_a_link_deletes_nothing(db, tmp_path):
    cwd = tmp_path / 'work'
    elsewhere = tmp_path / 'elsewhere'
    elsewhere.mkdir()
    (elsewhere / 'abc.jsonl').write_text('{}', encoding='utf-8')
    projects = tmp_path / 'claude-config' / 'projects'
    projects.mkdir(parents=True)
    _link_folder(projects / paths.encode_component(str(cwd)), elsewhere)
    row = _row(cwd, 'abc')
    _seed(db, row)
    with pytest.raises(Conflict, match='link'):
        _ask(db, row)
    assert (elsewhere / 'abc.jsonl').is_file()


def test_a_transcript_that_is_a_link_deletes_neither(db, tmp_path):
    cwd = tmp_path / 'work'
    target = _transcript(tmp_path, cwd, 'target.jsonl')
    try:
        os.symlink(target, target.parent / 'abc.jsonl')
    except OSError:
        pytest.skip('this account may not make a file link')
    row = _row(cwd, 'abc')
    _seed(db, row)
    with pytest.raises(Conflict, match='link'):
        _ask(db, row)
    assert target.is_file() and os.path.islink(target.parent / 'abc.jsonl')


@pytest.mark.parametrize('where', ['another project folder', 'another account', 'the default',
                                   'the archive', 'the active folder'])
def test_a_transcript_stored_elsewhere_is_not_taken_for_gone(db, tmp_path, where):
    cwd = tmp_path / 'work'
    default, mine, other = tmp_path / 'claude-config', _account(tmp_path, 'mine'), \
        _account(tmp_path, 'other')
    default.mkdir()
    home = {'another project folder': tmp_path / 'mine', 'another account': tmp_path / 'other',
            'the default': default, 'the archive': tmp_path / 'mine',
            'the active folder': tmp_path / 'active-config'}[where]
    folder = home / 'projects' / 'some-other-folder'
    if where == 'the archive':              # where the old app moves an archived session
        folder = home / 'projects' / paths.encode_component(str(cwd)) / 'archived'
    folder.mkdir(parents=True)
    (folder / 'abc.jsonl').write_text('{}', encoding='utf-8')
    row = _row(cwd, 'abc', account_id=mine.id)
    _seed(db, mine, other, row)
    with pytest.raises(Conflict, match='another folder or account'):
        _ask(db, row)
    assert (folder / 'abc.jsonl').is_file() and _stored(db, row).entity.deleted_at is None
    db.writer.execute(S.request_delete, {'actor': USER, 'session_id': row.id,
                                         'expected_version': _stored(db, row).version})
    _service(db)._settle_interrupted()
    got = _stored(db, row).entity
    assert got.deleted_at is None and got.delete_error and (folder / 'abc.jsonl').is_file()


def test_a_transcript_found_nowhere_is_gone_and_an_unreadable_home_is_not(db, tmp_path):
    there, away = _account(tmp_path, 'there'), _account(tmp_path, 'away', make=False)
    first = _row(tmp_path / 'work', 'abc', account_id=there.id)
    _seed(db, there, first)
    assert _ask(db, first)['deleted_at']            # no default home at all holds nothing
    second = _row(tmp_path / 'work', 'def', account_id=there.id)
    _seed(db, away, second)
    assert _ask(db, second)['deleted_at']           # nor does an account folder since removed
    third = _row(tmp_path / 'work', 'ghi', account_id=there.id)
    _seed(db, _account(tmp_path / 'unplugged', 'drive', make=False), third)
    with pytest.raises(Conflict, match='could not be read'):
        _ask(db, third)


def test_an_account_folder_that_is_a_file_could_not_be_read(db, tmp_path):
    there, odd = _account(tmp_path, 'there'), _account(tmp_path, 'odd', make=False)
    (tmp_path / 'odd').write_text('', encoding='utf-8')
    row = _row(tmp_path / 'work', 'abc', account_id=there.id)
    _seed(db, there, odd, row)
    with pytest.raises(Conflict, match='could not be read'):
        _ask(db, row)


def test_an_account_folder_that_is_not_there_is_not_taken_for_a_deleted_file(db, tmp_path):
    row = _row(tmp_path / 'work', 'abc')
    _seed(db, row)
    with pytest.raises(Conflict, match='account folder'):
        _ask(db, row)


@pytest.mark.parametrize('harness, ref, words', [('pi', 'abc', 'archive'),
                                                 ('claude_code', None, 'archive')])
def test_what_cannot_be_deleted_says_so_and_offers_archive(db, tmp_path, harness, ref, words):
    row = _row(tmp_path, ref, harness=harness)
    _seed(db, row)
    with pytest.raises(Conflict, match=words):
        _ask(db, row)


@pytest.mark.parametrize('held', ['abc', 'ABC'])
def test_a_live_execution_on_the_conversation_refuses(db, tmp_path, held):
    fake = FakeSessions('fake_a')
    fake.write('abc', [('user', 'x')])
    row = _row(tmp_path, 'abc', harness='fake_a')
    mid, pid, tid = (ids.new_id(k) for k in ('mission', 'plan', 'task'))
    _seed(db, row,
          entities.Mission(id=mid, workspace_id=ids.GLOBAL_WORKSPACE, title='M', objective='o',
                           state='EXECUTING'),
          entities.Plan(id=pid, mission_id=mid, state='APPROVED'),
          entities.Task(id=tid, plan_id=pid, mission_id=mid, key='t', title='T',
                        kind='code_change', state='RUNNING', max_attempts=2),
          entities.Execution(id=ids.new_id('execution'), task_id=tid, mission_id=mid, plan_id=pid,
                             attempt=1, state='PAUSED', harness_id='fake_a',
                             adapter_state={'session': held}))
    with pytest.raises(Conflict, match='execution'):
        _ask(db, row)
    assert os.path.isfile(fake.path('abc'))
