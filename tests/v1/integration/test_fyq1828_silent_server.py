"""fyq1828: a project on a server that does not answer holds up nothing else.

No test here touches a network or device path. "The network folder" is an ordinary folder
of the test that `folders._away` is told is one; the silent server is a replaced call that
waits (in this process) and a child that never answers."""
import builtins
import hashlib
import json
import os
import subprocess
import threading
import time

import pytest

from archeus.api import auth
from archeus.core import engine, ports, runtime
from archeus.core.application import errors, world
from archeus.core.domain import ids
from archeus.core.homes import Homes
from archeus.core.knowledge import ingest
from archeus.core.world import inspection, merge, review
from archeus.core.world.worker import NETWORK_POLL_S, UNCOUNTED_PAUSE_S, World, backoff
from archeus.harnesses.fake import FakeHarness
from archeus.harnesses.sessions import FakeSessions
from archeus.infra import folders
from v1.integration.test_world import Harness
from v1.judge.http import TempCore, request
from v1.judge.support import FixtureRepo, JudgeTerminal

TUNNEL = 'archeus.example.test'

pytestmark = pytest.mark.usefixtures('tool_homes')
#: how long a call on the silent server blocks: longer than any test allows
BLOCKED = 25
ANSWERS_AFTER = 12


class Server:
    """The network folder `tmp_path/srv`, answering until `silent()`."""

    def __init__(self, tmp_path, mp):
        self.mp, self.root = mp, str(tmp_path / 'srv')
        os.makedirs(self.root)
        self.looked, self.release = [], threading.Event()
        self.real_child = inspection._CHILD

    def under(self, path):
        if not isinstance(path, (str, os.PathLike)):
            return False
        at = os.path.normcase(os.path.normpath(os.fspath(path)))
        root = os.path.normcase(os.path.normpath(self.root))
        return at == root or at.startswith(root + os.sep)

    def network(self):
        real = folders._away
        self.mp.setattr(folders, '_away',
                        lambda p: folders.NETWORK if self.under(p) else real(p))

    def silent(self):
        """From here on it is a network folder that does not answer."""
        self.network()

        def guard(owner, name):
            real = getattr(owner, name)

            def stand_in(p, *a, **k):
                if self.under(p):
                    self.looked.append((name, str(p)))
                    self.release.wait(BLOCKED)
                    raise OSError('the server did not answer')
                return real(p, *a, **k)
            self.mp.setattr(owner, name, stand_in)

        for owner, names in ((os, ('stat', 'lstat', 'scandir', 'listdir')),
                             (os.path, ('realpath', 'isdir', 'isfile', 'exists', 'lexists')),
                             (builtins, ('open',))):
            for name in names:
                guard(owner, name)
        self.mp.setattr(inspection, '_CHILD', 'import time; time.sleep(600)')
        self.mp.setattr(inspection, 'WALK_SECONDS', 2.0)

    def answers(self):
        self.mp.undo()
        self.network()


@pytest.fixture
def srv(tmp_path):
    with pytest.MonkeyPatch.context() as mp:     # its own: `answers` undoes only this one
        server = Server(tmp_path, mp)
        yield server
        server.release.set()


@pytest.fixture
def core(archeus_home, monkeypatch):
    # no world pass: one under way when a folder turns network would still be reading it
    monkeypatch.setattr(World, 'pass_once', lambda self: {'changed': False})
    c = TempCore(archeus_home, remote_hosts=(TUNNEL,), ports=runtime.Ports(
        brain=ports.FixedPlanBrain(engine.SKELETON_PLAN), executors=[FakeHarness()],
        sessions=[FakeSessions()], terminal=JudgeTerminal(archeus_home))).start()
    yield c
    c.stop()


def _children(mp):
    """Every process of `inspection.apart` started from here on."""
    started, real = [], subprocess.Popen

    def popen(args, *a, **k):
        p = real(args, *a, **k)
        if isinstance(args, list) and inspection._CHILD in args:
            started.append(p)
        return p
    mp.setattr(subprocess, 'Popen', popen)
    return started


def _post(core, path, **body):
    return core.http('POST', path, body=dict(body, idempotency_key=ids.new_ulid()))


def _project(core, root, name):
    os.makedirs(os.path.join(root, '.git'))
    r = _post(core, '/v1/projects', name=name, root_paths=[root])
    assert r.status == 200, r.body
    return r.json()['project']['id']


def _write(core):
    """Some other write of Archeus, one that looks at no folder."""
    home = os.path.join(core.home, ids.new_ulid())         # a login folder of its own
    os.makedirs(home)
    r = _post(core, '/v1/accounts', harness_id='fake', label=ids.new_ulid(), auth_kind='api_key',
              home_ref=home)
    assert r.status == 200, r.body


def _meanwhile(core, send, other):
    """(*send*'s answer, *other*'s), both within the time a silent server must not take."""
    got = []
    t = threading.Thread(target=lambda: got.append(send()), daemon=True)
    at = time.monotonic()
    t.start()
    second = other()
    assert time.monotonic() - at < ANSWERS_AFTER, 'another write waited for the server'
    t.join(ANSWERS_AFTER)
    assert got, 'the request waited for the server'
    return got[0], second


# ── CLAUDE.md ──

def test_a_network_project_s_claude_md_is_not_written(core, tmp_path, srv):
    root = os.path.join(srv.root, 'p')
    p = _project(core, root, 'away')
    path = os.path.join(root, 'CLAUDE.md')
    with open(path, 'wb') as f:
        f.write(b'mine\n')
    base = hashlib.sha256(b'mine\n').hexdigest()
    listed = sorted(os.listdir(root))
    srv.silent()
    for send in (lambda: _post(core, '/v1/projects/%s/claude-md' % p, base_hash=base, text='new\n'),
                 lambda: _post(core, '/v1/projects/%s/claude-md/restore' % p, base_hash=base,
                               version='0' * 20 + '-' + '0' * 64)):
        saved, _ = _meanwhile(core, send, lambda: _write(core))
        assert saved.status == 409, saved.body
        assert 'Nothing was saved: edit the file itself.' in saved.body.decode('utf-8')
    assert srv.looked == []
    srv.answers()
    assert sorted(os.listdir(root)) == listed
    with open(path, 'rb') as f:
        assert f.read() == b'mine\n'


def test_a_local_project_still_saves_and_starts_no_process(core, tmp_path, monkeypatch):
    root = str(tmp_path / 'near')
    p = _project(core, root, 'near')
    started = _children(monkeypatch)
    r = _post(core, '/v1/projects/%s/claude-md' % p, base_hash='none', text='new\n')
    assert r.status == 200, r.body
    assert started == []


# ── the MCP switch ──

def _switch(core, project, digest):
    return _post(core, '/v1/opt-ins', owner_id=project, kind='mcp', name='db', opted_in=True,
                 shown_digest=digest)


def test_an_mcp_switch_of_a_network_project_gives_up_at_the_limit(core, tmp_path, srv):
    root = os.path.join(srv.root, 'p')
    p = _project(core, root, 'away')
    with open(os.path.join(root, '.mcp.json'), 'w') as f:
        json.dump({'mcpServers': {'db': {'command': 'x'}}}, f)
    with open(os.path.join(root, '.mcp.json'), 'rb') as f:
        shown = hashlib.sha256(f.read()).hexdigest()
    srv.silent()
    r, _ = _meanwhile(core, lambda: _switch(core, p, shown), lambda: _write(core))
    assert r.status == 400, r.body
    assert inspection.SLOW in r.body.decode('utf-8')
    assert core.http('GET', '/v1/opt-ins').json()['opt_ins'] == []
    srv.answers()
    assert _switch(core, p, 'f' * 64).status == 409          # not the file that was shown
    assert _switch(core, p, shown).status == 200


# ── the world worker ──

@pytest.fixture
def h(db, tmp_path):
    (tmp_path / 'repos').mkdir()
    return Harness(db, str(tmp_path / 'repos'))


def _away_and_near(h, srv):
    """A repository on the network folder, registered first, and a local one."""
    away = FixtureRepo.create('layered-ts', srv.root)
    h.register('away', repo=away)
    near = h.register('layered-python')
    return away, near


def _pass(h):
    got = []
    t = threading.Thread(target=lambda: got.append(h.world.pass_once()), daemon=True)
    t.start()
    t.join(ANSWERS_AFTER)
    assert got, 'the pass waited for the server'
    return got[0]


def _failures(h, repo):
    return [(i.state, i.failure) for i in h.inspections(repo.repository_id)
            if i.state != 'COMPLETED']


def test_a_silent_repository_is_unreadable_and_the_others_are_inspected(h, srv, monkeypatch):
    away, near = _away_and_near(h, srv)
    srv.silent()
    started = _children(monkeypatch)
    _pass(h)
    assert len(started) == 1                        # the network one only
    assert h.repo(near.repository_id).architecture_state == 'CONSISTENT'
    assert _failures(h, away) == [('FAILED', inspection.SILENT)]

    at = time.monotonic()
    assert h.world.pending() == 0                   # a status request asks no server
    _pass(h)
    assert len(started) == 1 and time.monotonic() - at < 2      # paused
    h.clock.skipped += backoff(1) + 1
    _pass(h)
    assert len(started) == 2
    h.clock.skipped += backoff(1) + 1                # the second pause is longer
    _pass(h)
    assert len(started) == 2
    assert srv.looked == []

    srv.answers()                                    # the real child, on a local folder
    h.clock.skipped += backoff(2)
    h.pump()
    assert h.repo(away.repository_id).architecture_state == 'CONSISTENT'
    [done] = [i for i in h.inspections(away.repository_id) if i.state == 'COMPLETED']
    assert done.languages and done.payload_sha256

    away.commit('more', {'added.py': 'import os\n'})      # the next one is compared with it
    h.clock.skipped += NETWORK_POLL_S + 1
    h.pump()
    _first, second = [i for i in h.inspections(away.repository_id) if i.state == 'COMPLETED']
    assert second.diff_from_previous['files_added'] == 1


def test_an_inspection_that_does_not_answer_fails_after_the_others(h, srv, monkeypatch):
    away, near = _away_and_near(h, srv)
    srv.network()
    order, real = [], inspection.apart

    def apart(what, arg, seconds):
        if what == 'inspect':
            order.append(h.repo(near.repository_id).architecture_state)
            raise TimeoutError(what)
        return real(what, arg, seconds)
    monkeypatch.setattr(inspection, 'apart', apart)
    h.pump()
    assert order == ['CONSISTENT']
    [(state, why)] = _failures(h, away)                 # its HEAD still answers
    assert state == 'FAILED' and why.startswith(inspection.TOO_LONG + ': the folder answers')


def test_a_folder_that_goes_silent_mid_inspection_is_inspected_when_it_answers(h, srv, monkeypatch):
    away, _near = _away_and_near(h, srv)
    srv.network()
    silent, asked, real = [False], [], inspection.apart

    def apart(what, arg, seconds):
        asked.append(what)
        silent[0] = silent[0] or what == 'inspect'      # it answers for its HEAD, then no more
        if silent[0]:
            raise TimeoutError(what)
        return real(what, arg, seconds)
    monkeypatch.setattr(inspection, 'apart', apart)
    for _ in range(world.MAX_ATTEMPTS + 1):
        silent[0] = False
        h.world.pass_once()
        n = len(asked)
        h.world.pass_once()
        assert len(asked) == n                          # paused, not asked again at once
        h.clock.skipped += backoff(1) + 1
    assert asked.count('inspect') == world.MAX_ATTEMPTS + 1
    assert _failures(h, away) == [('FAILED', inspection.SILENT)]

    monkeypatch.setattr(inspection, 'apart', real)      # the same HEAD, no commit in between
    h.pump()
    assert h.repo(away.repository_id).architecture_state == 'CONSISTENT'


def test_an_inspection_of_a_folder_that_went_silent_says_so(tmp_path, srv, monkeypatch):
    srv.network()

    def apart(what, arg, seconds):
        raise TimeoutError(what)
    monkeypatch.setattr(inspection, 'apart', apart)
    with pytest.raises(inspection.Unreadable) as e:
        inspection.look('inspect', srv.root)
    assert e.value.reason == inspection.SILENT


def test_a_network_repository_that_answers_is_asked_once_a_minute(h, srv, monkeypatch):
    _away_and_near(h, srv)
    srv.network()
    started = _children(monkeypatch)
    h.pump()
    del started[:]
    h.clock.skipped += 30
    _pass(h)
    assert started == []
    h.clock.skipped += 31
    _pass(h)
    assert len(started) == 1


def test_a_commit_during_the_inspection_costs_one_more_and_no_repeats(h, srv, monkeypatch):
    """The HEAD kept for a minute is older than the commit: with it every retry walks again."""
    away, _near = _away_and_near(h, srv)
    srv.network()
    walks, real = [], inspection.apart

    def apart(what, arg, seconds):
        got = real(what, arg, seconds)
        if what == 'inspect':
            walks.append(arg)
            if len(walks) == 1:
                away.commit('meanwhile', {'added.py': 'import os\n'})
        return got
    monkeypatch.setattr(inspection, 'apart', apart)
    h.pump()
    assert _failures(h, away) == [('FAILED', 'revision_moved_during')]
    h.clock.skipped += UNCOUNTED_PAUSE_S + 1
    h.pump()
    assert len(walks) == 2
    assert h.repo(away.repository_id).architecture_state == 'CONSISTENT'


def test_a_removed_folder_forgets_its_pause(h, srv):
    near = FixtureRepo.create('layered-python', h.parent)
    away = FixtureRepo.create('layered-ts', srv.root)
    roots = [near.path, away.path]
    made = h.run(world.create_project, name='p', root_paths=roots,
                 walked=inspection.search(roots))
    srv.silent()
    _pass(h)
    assert len(h.world.away) == 1
    h.run(world.remove_folder, project_id=made['project']['id'], path=away.path,
          expected_version=made['project']['version'])
    _pass(h)
    assert h.world.away == {}


def test_a_status_request_asks_no_server_it_never_asked(h, srv, monkeypatch):
    _away_and_near(h, srv)
    srv.silent()
    started = _children(monkeypatch)
    at = time.monotonic()
    h.world.pending()
    assert started == [] and time.monotonic() - at < 2


# ── containment ──

def test_a_link_that_leads_away_from_a_local_project_is_outside_it(core, account, tmp_path,
                                                                   monkeypatch):
    root = str(tmp_path / 'near')
    p = _project(core, root, 'near')
    link = os.path.join(root, 'link')
    os.makedirs(link)
    real = folders.unlookable
    monkeypatch.setattr(folders, 'unlookable', lambda at: folders.NETWORK
                        if os.path.normcase(str(at)).startswith(os.path.normcase(link))
                        else real(at))
    assert ingest.under_roots(os.path.join(root, 'n.md'), [root])
    assert not ingest.under_roots(os.path.join(link, 'n.md'), [root])
    r = _open(core, account, p, link)
    assert r.status >= 400 and 'outside the project' in r.body.decode('utf-8'), r.body


def test_a_local_session_in_a_project_with_a_network_root_resolves_it_not(
        core, account, tmp_path, srv):
    near, away = str(tmp_path / 'near'), os.path.join(srv.root, 'p')
    os.makedirs(os.path.join(away, '.git'))
    os.makedirs(os.path.join(near, '.git'))
    r = _post(core, '/v1/projects', name='p', root_paths=[away, near])
    assert r.status == 200, r.body
    srv.silent()
    r, _ = _meanwhile(core, lambda: _open(core, account, r.json()['project']['id'], near),
                      lambda: _write(core))
    assert r.status == 200, r.body
    assert srv.looked == []


# ── another device ──

def _paired(core, monkeypatch, scopes=auth.PAIR_SCOPES):
    mint = core.core.api.pairing.mint          # no pairing grants `admin` today: widened
    monkeypatch.setattr(core.core.api.pairing, 'mint',
                        lambda grant: mint(dict(grant, scopes=list(auth.SCOPES))))
    code = core.http('POST', '/v1/devices/pair/start', body={'scopes': list(scopes)})
    token = request(core.base_url, 'POST', '/v1/devices/pair/redeem',
                    body={'code': code.json()['code'], 'platform': 'web',
                          'pin': '482913'}).json()['token']
    return dict(token=token, headers={'Host': TUNNEL})


def test_another_device_neither_hands_off_nor_repeats_a_resume(core, account, tmp_path, srv,
                                                              monkeypatch):
    root = os.path.join(srv.root, 'p')
    p = _project(core, root, 'away')
    srv.network()
    opened = _open(core, account, p, root, launch=True)
    assert opened.status == 200, opened.body
    sid = opened.json()['id']
    resume = {'request_id': 'r1', 'deliver_brief': True}
    r = _post(core, '/v1/sessions/%s/resume' % sid, **resume)
    assert r.status == 200, r.body
    there = _paired(core, monkeypatch)
    srv.silent()
    for path, body in (('resume', resume), ('handoff', {'request_id': 'h1', 'harness_id': 'fake'})):
        r = core.http('POST', '/v1/sessions/%s/%s' % (sid, path),
                      body=dict(body, idempotency_key=ids.new_ulid()), **there)
        assert r.status == 409 and 'from the computer running Archeus' in r.body.decode(
            'utf-8'), (path, r.body)
    assert srv.looked == []
    assert len(core.http('GET', '/v1/sessions').json()['sessions']) == 1


# ── what a network folder holds ──

def _switches(core, owner, **kw):
    return core.http('GET', '/v1/opt-ins/available?owner=' + owner, **kw)


def _with_server(core, srv):
    root = os.path.join(srv.root, 'p')
    p = _project(core, root, 'away')
    for name, text in (('.mcp.json', json.dumps({'mcpServers': {'db': {'command': 'x'}}})),
                       ('CLAUDE.md', 'mine\n')):
        with open(os.path.join(root, name), 'w') as f:
            f.write(text)
    with open(os.path.join(root, '.mcp.json'), 'rb') as f:
        shown = hashlib.sha256(f.read()).hexdigest()
    srv.network()
    return p, shown


def test_the_switches_of_a_network_project_are_listed_within_the_limit(core, account, srv,
                                                                       monkeypatch):
    p, shown = _with_server(core, srv)
    assert _switch(core, p, shown).status == 200
    r = _switches(core, p)
    assert r.status == 200 and '"db"' in r.body.decode('utf-8'), r.body
    there = _paired(core, monkeypatch)
    srv.silent()
    started = _children(monkeypatch)

    r = _switches(core, p, **there)
    assert r.status == 409 and 'on the computer running Archeus' in r.body.decode('utf-8'), r.body
    r = _switches(core, account, **there)
    assert r.status == 200 and 'was left out of this list' in r.body.decode('utf-8'), r.body
    assert started == [] and srv.looked == []

    r, _ = _meanwhile(core, lambda: _switches(core, p), lambda: _write(core))
    assert r.status == 409 and 'did not answer in time' in r.body.decode('utf-8'), r.body
    r, _ = _meanwhile(core, lambda: _switches(core, account), lambda: _write(core))
    assert r.status == 200 and 'its folder did not answer' in r.body.decode('utf-8'), r.body
    assert srv.looked == []


def test_a_switch_reads_nothing_of_a_network_folder_inside_the_writer(core, srv, monkeypatch):
    p, shown = _with_server(core, srv)

    def answered_then_silent(what, root):
        srv.silent()
        return shown
    monkeypatch.setattr(inspection, 'asked', answered_then_silent)
    r, _ = _meanwhile(core, lambda: _switch(core, p, shown), lambda: _write(core))
    assert r.status == 200, r.body
    assert srv.looked == []


def test_a_network_claude_md_is_opened_within_the_limit(core, srv):
    p, _shown = _with_server(core, srv)
    path = '/v1/projects/%s/claude-md' % p
    r = core.http('GET', path)
    assert r.status == 200 and r.json()['text'] == 'mine\n', r.body
    srv.silent()
    r, _ = _meanwhile(core, lambda: core.http('GET', path), lambda: _write(core))
    assert r.status == 409 and 'did not answer in time' in r.body.decode('utf-8'), r.body
    with core.core.db.read() as conn:          # what a review reads the rules with
        assert review._rules(conn, p, Homes()) == ('', 'unreadable')
    assert srv.looked == []


# ── sessions ──

@pytest.fixture
def account(core):
    home = os.path.join(core.home, 'login')
    os.makedirs(home)
    r = _post(core, '/v1/accounts', harness_id='fake', label='a', auth_kind='api_key',
              home_ref=home)
    assert r.status == 200, r.body
    return r.json()['id']


def test_listing_conversations_asks_no_network_project_s_server(core, account, tmp_path, srv):
    _project(core, os.path.join(srv.root, 'p'), 'away')
    srv.silent()
    r, _ = _meanwhile(core, lambda: core.http(
        'GET', '/v1/accounts/%s/conversations' % account), lambda: _write(core))
    assert r.status == 200, r.body
    assert srv.looked == []


def _open(core, account, project, root, **kw):
    return _post(core, '/v1/sessions', harness_id='fake', account_id=account, cwd=root,
                 project_id=project, **kw)


def test_a_session_in_a_network_folder_waits_for_no_silent_server(core, account, tmp_path, srv):
    root = os.path.join(srv.root, 'p')
    p = _project(core, root, 'away')
    srv.network()
    r = _open(core, account, p, root)                    # it answers: recorded as before
    assert r.status == 200, r.body
    srv.silent()
    r, _ = _meanwhile(core, lambda: _open(core, account, p, root, launch=True),
                      lambda: _write(core))
    assert r.status >= 400 and 'did not answer in time' in r.body.decode('utf-8'), r.body
    assert srv.looked == []
    assert len(core.http('GET', '/v1/sessions').json()['sessions']) == 1


def test_another_device_starts_nothing_in_a_network_folder(core, account, tmp_path, srv,
                                                           monkeypatch):
    root = os.path.join(srv.root, 'p')
    p = _project(core, root, 'away')
    srv.network()
    opened = _open(core, account, p, root)
    assert opened.status == 200, opened.body
    sid = opened.json()['id']
    code = core.http('POST', '/v1/devices/pair/start', body={'scopes': list(auth.PAIR_SCOPES)})
    token = request(core.base_url, 'POST', '/v1/devices/pair/redeem',
                    body={'code': code.json()['code'], 'platform': 'web'}).json()['token']
    srv.silent()
    started = _children(monkeypatch)
    for path, body in (
            ('/v1/sessions', {'harness_id': 'fake', 'account_id': account, 'cwd': root,
                              'project_id': p, 'launch': True}),
            ('/v1/sessions/%s/resume' % sid, {'request_id': 'r1'})):
        r = core.http('POST', path, body=dict(body, idempotency_key=ids.new_ulid()),
                      token=token, headers={'Host': TUNNEL})
        assert r.status >= 400 and 'from the computer running Archeus' in r.body.decode(
            'utf-8'), r.body
    assert started == [] and srv.looked == []


def test_notes_are_judged_under_a_network_root_by_text(tmp_path, srv):
    srv.silent()
    near = str(tmp_path / 'near')
    os.makedirs(near)
    at = time.monotonic()
    assert ingest.under_roots(os.path.join(near, 'n.md'), [srv.root, near])
    assert time.monotonic() - at < ANSWERS_AFTER and srv.looked == []


# ── merge ──

SENTENCE = ('This project is on a network folder, where Archeus does not merge. '
            'Merge in a terminal.')


def test_a_merge_on_a_network_folder_is_refused_before_git(tmp_path, srv, monkeypatch):
    from archeus.node.local import LocalNode
    srv.silent()
    called = []
    for name in ('project_git', 'person_git_settings', 'tree_session'):
        monkeypatch.setattr(LocalNode, name, staticmethod(lambda *a, **k: called.append(a)))
    path, rid = os.path.join(srv.root, 'p'), ids.new_id('repository')
    said = merge.preview(rid, path, 'tree', [], [], (path,), Homes())
    assert (said['status'], said['why']) == ('refused', SENTENCE)
    with pytest.raises(errors.Conflict) as e:
        merge.merge(rid, path, 'tree', 'a' * 40, 'main', 'b' * 40, [], [], (path,), Homes())
    assert str(e.value) == SENTENCE
    assert called == [] and srv.looked == []


def test_a_merge_of_a_local_repository_resolves_no_network_folder(tmp_path, srv, monkeypatch):
    srv.silent()
    near = str(tmp_path / 'near')
    os.makedirs(near)
    main = {'path': near, 'branch': 'main'}
    monkeypatch.setattr(merge.worktrees, 'WINDOWS', True)
    monkeypatch.setattr(merge, '_pick', lambda *a: ([], main, {'path': near, 'branch': 'x'}))
    monkeypatch.setattr(merge, '_in_session', lambda t, what, body: 'judged')
    at = time.monotonic()
    assert merge._looked('r', near, 't', [], [], (srv.root, near), str, False) == 'judged'
    assert time.monotonic() - at < ANSWERS_AFTER and srv.looked == []
