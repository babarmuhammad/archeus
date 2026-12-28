"""AppContainerBoundary over fake bindings and a fake access list: no test here reaches Windows."""
import contextlib
import os
import threading
from dataclasses import replace
from types import SimpleNamespace

import pytest

from archeus.core.domain import ids
from archeus.node import broker as B_
from archeus.node import appcontainer_boundary as B
from archeus.node import appcontainer_launch as L
from archeus.node import isolation as iso
from archeus.node import mxc_context, mxc_ledger, staging
from archeus.node.appcontainer_run import AppContainerRun
from archeus.node.mxc_context import MxcIsolationContext
from archeus.node.pv20_switches import Pv20Switches
from archeus.node.win32_mxc import Win32Error

from .test_pv20_isolation import (FakeBoundary, FakeNode, make_satisfying_request,
                                  new_execution_id, os_tripwire)  # noqa: F401
from .test_appcontainer_run import Host, Sink
from .test_pipe_transport import LIMITS, Rig, binding

OPEN = Pv20Switches(**{name: True for name in Pv20Switches.__dataclass_fields__})
ME = 'S-1-5-21-1-2-3-1001'
MASK = {'rw': 0x1301BF, 'rx': 0x1200A9}
PARTS = ('bindings', 'jobs', 'ledger', 'process_reader', 'watchdog')


def _key(path):
    return os.path.normcase(os.path.normpath(path))


class Bindings:
    """The profile calls of the binding contract; `errors[name]` is raised by that call."""

    def __init__(self):
        self.standing, self.deleted, self.errors, self.authority = set(), [], {}, '2'

    def _call(self, call):
        if call in self.errors:
            raise self.errors[call]

    def derive_sid(self, name):
        self._call('derive_sid')
        return 'S-1-15-%s-%s' % (self.authority, name.rpartition('.')[2])

    def profile_exists(self, name):
        self._call('profile_exists')
        return name in self.standing

    def delete_profile(self, name):
        self._call('delete_profile')
        self.deleted.append(name)
        self.standing.discard(name)

    def create_profile(self, name):
        raise AssertionError('the boundary makes no profile: the launch does')


class Jobs(iso.DaclReaders, FakeBoundary):
    """The real grant readers over a synthetic access list, the fake Job."""

    def __init__(self):
        FakeBoundary.__init__(self)
        self.acl = {}

    def dacl(self, path):
        return self.acl.get(_key(path), [])

    def _user_sid(self):
        return ME


def make(tmp_path, **over):
    parts = dict(bindings=Bindings(), jobs=Jobs(), ledger=mxc_ledger.Ledger(tmp_path / 'ledger'),
                 process_reader=lambda pid: None, watchdog=object(), switches=OPEN)
    parts.update(over)
    return B.AppContainerBoundary(**parts)


def setup(tmp_path, *, entries=True):
    boundary = make(tmp_path)
    req = make_satisfying_request(new_execution_id(), str(tmp_path / 'x'))
    if entries:
        sid = boundary.derive_sid(req.execution_id)
        for g in req.grants:
            boundary.jobs._part.acl[_key(g.path)] = [(0, sid, MASK[g.access], 3)]
    return iso.Isolation(FakeNode(), boundary=boundary, plan=lambda spec: req), boundary, req


def journal(boundary, execution_id, seq=1, *, ownership=True, owned=None, disposal=False):
    name = mxc_ledger.journal_name(execution_id, seq)
    ledger, digest = boundary.ledger, '0' * 64
    ledger.append(name, 'intent', requested_policy_digest=digest, planned=[], applied=[],
                  observed={})
    if ownership:
        tag = 'appcontainer-profile:' + iso.profile_name(execution_id)
        ledger.append(name, 'ownership', pid=4242, create_time=7, requested_policy_digest=digest,
                      applied=[], observed={}, owned=[tag] if owned is None else owned)
    if disposal:
        ledger.append(name, 'disposal', verified_absent=True)
    return name


def leave_profile(boundary, execution_id):
    name = iso.profile_name(execution_id)
    boundary.bindings._part.standing.add(name)
    return name


def test_without_entries_the_grants_are_not_established(tmp_path):
    authority, _, req = setup(tmp_path, entries=False)
    with pytest.raises(iso.IsolationUnavailable) as err:
        authority.establish(req)
    assert err.value.reason == 'condition_unmet:grants'
    assert authority.record(req.execution_id).state == 'failed'


def test_with_entries_it_establishes_and_tears_down_clean(tmp_path):
    authority, boundary, req = setup(tmp_path)
    rec = authority.establish(req)
    assert rec.sid == boundary.derive_sid(req.execution_id) and rec.sid.startswith('S-1-15-2-')
    assert authority.teardown(req.execution_id, reason='ended')['profile'] == 'torn_down'
    assert boundary.bindings._part.deleted == []


def test_a_hard_link_in_a_granted_folder_refuses_it(tmp_path):
    authority, _, req = setup(tmp_path)
    outside = tmp_path / 'outside.txt'
    outside.write_text('x')
    os.link(outside, os.path.join(req.workspace, 'second-name'))
    with pytest.raises(iso.IsolationUnavailable) as err:
        authority.establish(req)
    assert err.value.reason == 'condition_unmet:grants'


def test_administrators_may_write_a_run_folder_and_another_user_may_not(tmp_path):
    """Owner Q520: most folders inherit a write for Administrators."""
    authority, boundary, req = setup(tmp_path / 'a')
    boundary.jobs._part.acl[_key(req.workspace)].append((0, 'S-1-5-32-544', MASK['rw'], 3))
    assert authority.establish(req)
    authority, boundary, req = setup(tmp_path / 'b')
    boundary.jobs._part.acl[_key(req.workspace)].append((0, 'S-1-5-21-9-9-9-1001', MASK['rw'], 3))
    with pytest.raises(iso.IsolationUnavailable) as err:
        authority.establish(req)
    assert err.value.reason == 'condition_unmet:no_broad_grants'


@pytest.mark.parametrize('generations', [1, 2])
def test_a_journalled_leftover_is_deleted(tmp_path, generations):
    authority, boundary, req = setup(tmp_path)
    authority.establish(req)
    for seq in range(1, generations + 1):
        journal(boundary, req.execution_id, seq)
    name = leave_profile(boundary, req.execution_id)
    assert authority.teardown(req.execution_id, reason='ended')['profile'] == 'torn_down'
    assert boundary.bindings._part.deleted == [name]


def test_a_failed_delete_quarantines(tmp_path):
    authority, boundary, req = setup(tmp_path)
    authority.establish(req)
    journal(boundary, req.execution_id)
    leave_profile(boundary, req.execution_id)
    boundary.bindings._part.errors['delete_profile'] = Win32Error('DeleteAppContainerProfile', 5)
    assert authority.teardown(req.execution_id, reason='ended')['profile'] == 'quarantined'
    assert authority.record(req.execution_id).state == 'quarantined'


@pytest.mark.parametrize('journals', [
    [], [dict(ownership=False)], [dict(owned=['appcontainer-profile:other'])],
    [dict(disposal=True)], [dict(), dict(ownership=False)]],
    ids=['no journal', 'intent only', 'another name', 'disposed', 'latest has none'])
def test_a_leftover_without_an_ownership_row_is_not_deleted(tmp_path, journals):
    authority, boundary, req = setup(tmp_path)
    authority.establish(req)
    for seq, shape in enumerate(journals, 1):
        journal(boundary, req.execution_id, seq, **shape)
    leave_profile(boundary, req.execution_id)
    assert authority.teardown(req.execution_id, reason='ended')['profile'] == 'quarantined'
    assert boundary.bindings._part.deleted == []
    assert 'profile_unowned' in authority.record(req.execution_id).reason


def test_a_damaged_journal_owns_nothing(tmp_path):
    boundary = make(tmp_path)
    eid = new_execution_id()
    name = journal(boundary, eid)
    with open(os.path.join(boundary.ledger.root, name + '.jsonl'), 'ab') as f:
        f.write(b'torn')
    leave_profile(boundary, eid)
    with pytest.raises(iso.IsolationUnavailable, match='profile_unowned'):
        boundary.delete_profile(eid)
    assert boundary.bindings._part.deleted == []


def test_a_standing_profile_nothing_recorded_is_never_adopted(tmp_path):
    authority, boundary, req = setup(tmp_path)
    leave_profile(boundary, req.execution_id)
    with pytest.raises(iso.IsolationUnavailable) as err:
        authority.establish(req)
    assert err.value.reason == 'profile_preexisting'
    assert boundary.bindings._part.deleted == []


def test_an_unfinished_generation_refuses_the_identity(tmp_path):
    boundary = make(tmp_path)
    eid = new_execution_id()
    journal(boundary, eid)
    with pytest.raises(iso.IsolationUnavailable, match='generation_unresolved'):
        boundary.create_profile(eid)


def test_a_record_with_another_sid_is_invalid(tmp_path):
    authority, boundary, req = setup(tmp_path)
    authority.establish(req)
    boundary.bindings._part.authority = '3'
    assert authority.record(req.execution_id).state == 'invalid'


@pytest.mark.parametrize('standing, state', [(False, mxc_ledger.DEAD_CLEAN),
                                             (True, mxc_ledger.DEAD_UNVERIFIED)])
def test_a_crashed_journal_is_read_by_the_profile(tmp_path, standing, state):
    authority, boundary, req = setup(tmp_path)
    name = journal(boundary, req.execution_id)
    if standing:
        leave_profile(boundary, req.execution_id)
    assert authority.reconcile_ledger() == {name: state}
    assert boundary.bindings._part.deleted == []


@pytest.mark.parametrize('error', [Win32Error('call', 5), RuntimeError('r'), ValueError('v')])
@pytest.mark.parametrize('call, member', [
    ('derive_sid', 'derive_sid'), ('derive_sid', 'create_profile'),
    ('profile_exists', 'profile_exists'), ('profile_exists', 'create_profile'),
    ('profile_exists', 'delete_profile'), ('delete_profile', 'delete_profile')])
def test_every_binding_error_is_isolation_unavailable(tmp_path, call, member, error):
    boundary = make(tmp_path)
    eid = new_execution_id()
    if call == 'delete_profile':
        journal(boundary, eid)
        leave_profile(boundary, eid)
    boundary.bindings._part.errors[call] = error
    with pytest.raises(iso.IsolationUnavailable) as err:
        getattr(boundary, member)(eid)
    assert err.value.__cause__ is error


def test_a_job_error_and_an_unlistable_ledger_are_isolation_unavailable(tmp_path):
    jobs = Jobs()
    jobs.active = [OSError('job')]
    boundary = make(tmp_path, jobs=jobs)
    with pytest.raises(iso.IsolationUnavailable):
        boundary.job_active_processes(1)
    eid = new_execution_id()
    leave_profile(boundary, eid)
    os.rmdir(boundary.ledger.root)
    with pytest.raises(iso.IsolationUnavailable):
        boundary.delete_profile(eid)


def test_a_complete_boundary_is_available_only_with_the_switch_open(tmp_path):
    assert make(tmp_path).available() is True
    assert make(tmp_path, switches=None).available() is False
    assert make(tmp_path, switches=Pv20Switches()).available() is False


@pytest.mark.parametrize('missing', PARTS)
def test_every_part_is_needed(tmp_path, missing):
    assert make(tmp_path, **{missing: None}).available() is False


def test_a_boundary_given_nothing_refuses_and_reconciles_nothing():
    boundary = B.AppContainerBoundary(switches=OPEN)
    eid = new_execution_id()
    assert boundary.available() is False and boundary.reconcile() == {}
    for member in ('derive_sid', 'create_profile', 'delete_profile', 'profile_exists',
                   'create_job'):
        with pytest.raises(iso.IsolationUnavailable):
            getattr(boundary, member)(eid)


def test_it_has_no_capability_and_the_mxc_context(tmp_path):
    boundary = make(tmp_path)
    assert boundary.context is MxcIsolationContext
    assert boundary.id == 'appcontainer' and boundary.capability_grants() == ()


# ── the launch ──

#: every name base._isolated_env and base._verifier_env build, but the broker's three and
#: ARCHEUS_HOOK_CMD
CORE_NAMES = (
    'TEMP', 'TMP', 'CLAUDE_CONFIG_DIR', 'USERPROFILE', 'HOME', 'APPDATA', 'LOCALAPPDATA',
    'HOMEDRIVE', 'HOMEPATH', 'ARCHEUS_EXECUTION_ID', 'ARCHEUS_HOME', 'ARCHEUS_HOOK_TOKEN',
    'GIT_CONFIG_NOSYSTEM', 'GIT_TERMINAL_PROMPT', 'GIT_ASKPASS', 'GIT_CONFIG_COUNT',
    'GIT_CONFIG_KEY_0', 'GIT_CONFIG_VALUE_0', 'SystemRoot', 'windir', 'SystemDrive', 'ComSpec',
    'PATH')


def environment(tmp_path, folder, path=None):
    system = tmp_path / 'system'
    system.mkdir(exist_ok=True)
    env = {name: 'x' for name in CORE_NAMES}
    env.update(dict.fromkeys(('TEMP', 'TMP', 'CLAUDE_CONFIG_DIR', 'USERPROFILE', 'HOME',
                              'APPDATA', 'LOCALAPPDATA'), folder))
    env['HOMEDRIVE'], env['HOMEPATH'] = os.path.splitdrive(folder)
    env['SystemRoot'] = str(system)
    env['PATH'] = str(system) if path is None else path
    return env


class Machine(Host):
    """The launch's bindings and the boundary's: the profile the launch makes and deletes."""

    def __init__(self, program=lambda ends, killed: 0, **kw):
        super().__init__(program, **kw)

    def derive_sid(self, name):
        return 'S-1-15-2-' + name.rpartition('.')[2]


@pytest.fixture(autouse=True)
def no_process_lookup(monkeypatch):
    monkeypatch.setattr(mxc_context, 'base_create_time', lambda pid: 7)


def launchable(tmp_path, host=None, **over):
    host = host or Machine()
    boundary = make(tmp_path, bindings=host, watchdog=host, **over)
    req = make_satisfying_request(new_execution_id(), str(tmp_path / 'x'))
    sid = boundary.derive_sid(req.execution_id)
    for g in req.grants:
        boundary.jobs._part.acl[_key(g.path)] = [(0, sid, MASK[g.access], 3)]
    if over.get('transport') is not None and 'relay' not in over:
        add_relay(tmp_path, boundary, sid)
    authority = iso.Isolation(FakeNode(), boundary=boundary, plan=lambda spec: req)
    return authority, boundary, req, host


def add_relay(tmp_path, boundary, sid, access='rx'):
    """A stand-in for the built relay, on a folder the run may read."""
    folder = tmp_path / 'built-relay'
    folder.mkdir(exist_ok=True)
    (folder / 'relay.exe').write_bytes(b'MZ')
    boundary.relay = lambda: str(folder / 'relay.exe')
    boundary.jobs._part.acl[_key(str(folder))] = [(0, sid, MASK[access], 3)]
    return str(folder)


def launch(tmp_path, boundary, authority, req, env=None, **kw):
    profile = authority.establish(req).profile
    env = environment(tmp_path, req.state_dir) if env is None else env
    return boundary.launch(['C:\\a.exe'], cwd=req.workspace, env=env, profile=profile,
                           job=authority.held_job(req.execution_id), stdin=None, stdout=None,
                           **{'timeout_ms': 30000, **kw})


def finish(run):
    sink = Sink()
    run.process.attach(sink, lambda size: b'')
    return run.wait(), sink.data


def test_a_run_that_exits_writes_its_completion_and_the_next_one_is_admitted(tmp_path):
    authority, boundary, req, host = launchable(tmp_path)
    assert finish(launch(tmp_path, boundary, authority, req))[0] == 0
    name = mxc_ledger.journal_name(req.execution_id, 1)
    records, _ = mxc_ledger.read_records(boundary.ledger.journal(name), name)
    assert records[-1]['op'] == 'completion' and host.profiles == set()
    assert finish(launch(tmp_path, boundary, authority, req))[0] == 0
    assert boundary.ledger.journal(mxc_ledger.journal_name(req.execution_id, 2))


def test_an_unfinished_generation_starts_nothing(tmp_path):
    authority, boundary, req, host = launchable(tmp_path)
    profile = authority.establish(req).profile
    journal(boundary, req.execution_id)
    with pytest.raises(iso.IsolationUnavailable, match='generation_unresolved'):
        boundary.launch(['C:\\a.exe'], cwd=req.workspace,
                        env=environment(tmp_path, req.state_dir), profile=profile, job='j',
                        stdin=None, stdout=None, timeout_ms=1000)
    assert host.created is None


def test_the_child_gets_exactly_the_names_core_built(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_TEST_OF_CORES_OWN', 'secret')
    authority, boundary, req, host = launchable(tmp_path)
    env = environment(tmp_path, req.state_dir)
    env['ARCHEUS_HOOK_TOKEN'], env['UNKNOWN'] = 'hook_abc', 'secret'
    env['ANTHROPIC_BASE_URL'] = 'http://127.0.0.1:1'
    finish(launch(tmp_path, boundary, authority, req, env))
    built = host.created[1]
    assert built['ARCHEUS_HOOK_TOKEN'] == 'hook_abc'
    assert set(built) == set(CORE_NAMES)


@pytest.mark.parametrize('name', ['TEMP', 'USERPROFILE', 'CLAUDE_CONFIG_DIR', 'HOMEPATH'])
def test_a_folder_variable_outside_the_writable_folders_starts_nothing(tmp_path, name):
    authority, boundary, req, host = launchable(tmp_path)
    env = environment(tmp_path, req.state_dir)
    env[name] = str(tmp_path)
    with pytest.raises(iso.IsolationUnavailable, match='stage'):
        launch(tmp_path, boundary, authority, req, env)
    assert host.created is None


def test_the_path_names_only_read_only_stages_and_the_system_folder(tmp_path):
    authority, boundary, req, host = launchable(tmp_path)
    env = environment(tmp_path, req.state_dir)
    good = [req.grant_for('runtime').path, env['SystemRoot']]
    env['PATH'] = os.pathsep.join(good)
    finish(launch(tmp_path, boundary, authority, req, env))
    assert host.created[1]['PATH'] == os.pathsep.join(good)
    host.created = None
    for outside in (str(tmp_path), req.workspace):
        env['PATH'] = os.pathsep.join(good + [outside])
        with pytest.raises(iso.IsolationUnavailable, match='stage.*PATH'):
            launch(tmp_path, boundary, authority, req, env)
    assert host.created is None


@pytest.mark.parametrize('change', ['link', 'entry'])
def test_a_granted_folder_that_changed_is_not_resumed(tmp_path, change):
    host = Machine()
    authority, boundary, req, host = launchable(tmp_path, host)
    outside = tmp_path / 'outside.txt'
    outside.write_text('x')
    folder = req.grant_for('hook').path

    def spoil():
        if change == 'link':
            os.link(outside, os.path.join(folder, 'second-name'))
        else:
            boundary.jobs._part.acl[_key(folder)] = []
    host.at['create_suspended'] = spoil
    with pytest.raises(iso.IsolationUnavailable, match='grant_lost'):
        launch(tmp_path, boundary, authority, req)
    assert 'resume' not in host.log and all(f.closed for f in host.parents)


def test_nothing_is_created_without_a_deadline_a_profile_or_the_switch(tmp_path):
    authority, boundary, req, host = launchable(tmp_path)
    with pytest.raises(iso.IsolationUnavailable, match='run_timeout'):
        launch(tmp_path, boundary, authority, req, timeout_ms=None)
    with pytest.raises(iso.IsolationUnavailable, match='profile_unknown'):
        boundary.launch(['C:\\a.exe'], cwd=req.workspace, env={}, profile='other', job='j',
                        stdin=None, stdout=None, timeout_ms=1000)
    boundary.switches = Pv20Switches()
    with pytest.raises(iso.IsolationUnavailable):
        boundary.launch(['C:\\a.exe'], cwd=req.workspace, env={}, profile='other', job='j',
                        stdin=None, stdout=None, timeout_ms=1000)
    assert host.created is None


def test_the_context_runs_it_and_the_stream_file_has_the_output(tmp_path):
    big = b'#' * (1 << 20)          # many times what a pipe buffer holds

    def program(ends, killed):
        view = memoryview(ends.stdin.read(100) + big)
        while view:
            view = view[ends.stdout.write(view):]
        ends.stderr.write(b'|err')
        return 0
    authority, boundary, req, host = launchable(tmp_path, Machine(program))
    paths = SimpleNamespace(prompt=str(tmp_path / 'prompt'), stream=str(tmp_path / 'stream'))
    (tmp_path / 'prompt').write_bytes(b'hello')
    context = boundary.context(authority, replace(req, limits=(('timeout_s', 30),)))
    child, _ = context.launch(['C:\\a.exe'], cwd=req.workspace,
                              env=environment(tmp_path, req.state_dir), paths=paths)
    assert child.wait(10) == 0 and child.fault is None
    with open(paths.stream, 'rb') as f:
        assert sorted(f.read()) == sorted(b'hello|err' + big)


def verify_request(tmp_path):
    def d(name):
        (tmp_path / name).mkdir(exist_ok=True)
        return str(tmp_path / name)
    checkout = d('checkout')
    grants = (iso.Grant(checkout, 'rw', 'checkout'), iso.Grant(d('scratch'), 'rw', 'scratch'),
              iso.Grant(d('toolchain'), 'rx', 'toolchain'))
    return iso.IsolationRequest(
        execution_id=iso.Principal('verify', ids.new_id('verification'), 0).key,
        workspace=checkout, grants=grants, core_state=d('core_state'), state_dir='',
        mailbox='', response='', sentinel='', spawn_config='', broker='')


@pytest.mark.parametrize('outside', [False, True])
def test_a_confined_check_gives_its_exit_code_and_output_through_run_confined(
        tmp_path, monkeypatch, outside):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))

    def program(ends, killed):
        ends.stdout.write(b'checked')
        return 3
    host = Machine(program)
    boundary = make(tmp_path, bindings=host, watchdog=host)
    req = verify_request(tmp_path)
    sid = boundary.derive_sid(req.execution_id)
    for g in req.grants:
        boundary.jobs._part.acl[_key(g.path)] = [(0, sid, MASK[g.access], 3)]
    authority = iso.Isolation(FakeNode(), boundary=boundary, plan=lambda spec: req)
    scratch, tools = req.grant_for('scratch').path, req.grant_for('toolchain').path
    env = environment(tmp_path, scratch,
                      os.pathsep.join([tools, str(tmp_path)]) if outside else tools)
    for name in [n for n in env if n.startswith(('ARCHEUS', 'GIT', 'CLAUDE'))]:
        del env[name]
    for name in ('stdin', 'out.log'):       # run_confined's caller creates both
        (tmp_path / name).write_bytes(b'')
    result = authority.run_confined(
        req, ['C:\\a.exe'], env=env, timeout=30, out_path=str(tmp_path / 'out.log'),
        stdin_path=str(tmp_path / 'stdin'), record=lambda r: None, keep=100)
    if outside:
        assert result['error'].startswith('launch_failed') and host.created is None
    else:
        assert result['error'] is None, result['error']
        assert (result['exit_code'], result['output']) == (3, b'checked')


class Broker:
    def __init__(self, log, address):
        self.log, self.address = log, address

    def reach(self, key):
        self.log.append('reach')
        return self.address

    def revoke(self, key):
        self.log.append('revoke')


class Pair:
    def __init__(self, log):
        self.log, self.closed = log, False

    @contextlib.contextmanager
    def client(self):
        yield 99

    def close(self):
        self.log.append('close')
        self.closed = True


class Transport:
    def __init__(self, log, address='p1'):
        self.log, self.broker = log, Broker(log, address)
        self.one = Pair(log)

    def pair(self, address):
        self.log.append('pair')
        return self.one

    def serve(self, address, requester):
        self.log.append('serve')


BROKERED = {'ANTHROPIC_BASE_URL': 'http://127.0.0.1:9', 'ANTHROPIC_AUTH_TOKEN': 'brk_t',
            'CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC': '1'}


def test_the_pipe_is_served_before_the_start(tmp_path):
    host = Machine()
    transport = Transport(host.log)
    authority, boundary, req, _ = launchable(tmp_path, host, transport=transport)
    env = environment(tmp_path, req.state_dir)
    env.update(BROKERED, ANTHROPIC_API_KEY='k', ANTHROPIC_UNIX_SOCKET='s')
    run = launch(tmp_path, boundary, authority, req, env)
    wanted = ['reach', 'pair', 'serve', 'create_profile', 'create_suspended', 'resume']
    assert [c for c in host.log if c in wanted] == wanted
    relay = str(tmp_path / 'built-relay' / 'relay.exe')
    assert host.extra == 99
    assert host.created[0] == (relay, '99', os.path.join('root', 's'), 'C:\\a.exe')
    built = host.created[1]
    assert set(built) == set(CORE_NAMES) | set(BROKERED)
    assert all(built[name] == value for name, value in BROKERED.items())
    # Core's own PATH is not the run's: the staged runtime and the system's programs
    assert built['PATH'] == os.pathsep.join(
        [os.path.normpath(req.grant_for('runtime').path),
         os.path.join(env['SystemRoot'], 'System32')])
    finish(run)
    assert transport.one.closed and 'revoke' in host.log


@pytest.mark.parametrize('step', ['create_profile', 'create_suspended', 'is_in_job', 'resume'])
def test_a_refused_start_closes_the_pair_and_leaves_nothing(tmp_path, step):
    host = Machine(fail=step)
    transport = Transport(host.log)
    authority, boundary, req, _ = launchable(tmp_path, host, transport=transport)
    before = set(threading.enumerate())
    with pytest.raises(iso.IsolationUnavailable):
        launch(tmp_path, boundary, authority, req)
    assert transport.one.closed and all(f.closed for f in host.parents)
    host.killed.set()
    for t in set(threading.enumerate()) - before:
        t.join(10)
    assert set(threading.enumerate()) <= before


def test_a_start_refused_before_it_began_closes_the_pair(tmp_path):
    host = Machine()
    transport = Transport(host.log)
    authority, boundary, req, _ = launchable(tmp_path, host, transport=transport)
    profile = authority.establish(req).profile
    with pytest.raises(L.LaunchError, match='Job'):
        boundary.launch(['C:\\a.exe'], cwd=req.workspace,
                        env=environment(tmp_path, req.state_dir), profile=profile, job=None,
                        stdin=None, stdout=None, timeout_ms=1000)
    assert transport.one.closed and 'revoke' in host.log and host.created is None


@pytest.mark.parametrize('step', ['serve', 'create_suspended', 'resume', 'no job'])
def test_a_refused_start_on_the_real_transport_leaves_no_thread_and_no_pipe(
        tmp_path, monkeypatch, step):
    host = Machine(fail=step)
    rig = Rig()
    authority, boundary, req, _ = launchable(tmp_path, host, transport=rig.transport)
    profile = authority.establish(req).profile
    rig.broker.issue(binding(execution_id=req.execution_id, principal=profile, limits=LIMITS))
    if step == 'serve':
        def refuse(*a):
            raise B_.BrokerUnavailable('refused')
        monkeypatch.setattr(rig.transport, 'serve', refuse)
    before = set(threading.enumerate())
    try:
        with pytest.raises(Exception):
            boundary.launch(['C:\\a.exe'], cwd=req.workspace,
                            env=environment(tmp_path, req.state_dir), profile=profile,
                            job=None if step == 'no job' else 'j', stdin=None, stdout=None,
                            timeout_ms=30000)
        assert rig.pairs[0].closed and rig.broker.reach(req.execution_id) is None
        host.killed.set()
        for t in set(threading.enumerate()) - before:
            t.join(10)
        assert set(threading.enumerate()) <= before
    finally:
        rig.broker.close()


def refused_early(tmp_path, boundary, req, profile, why):
    env = environment(tmp_path, req.state_dir)
    kw = dict(cwd=req.workspace, env=env, profile=profile, job='j', stdin=None, stdout=None,
              timeout_ms=30000)
    if why == 'environment':
        env['TEMP'] = str(tmp_path)
    elif why == 'cwd':
        kw['cwd'] = req.grant_for('runtime').path
    elif why == 'generation':
        journal(boundary, req.execution_id)
    elif why == 'deadline':
        kw['timeout_ms'] = None
    elif why == 'unavailable':
        boundary.switches = Pv20Switches()
    with pytest.raises((iso.IsolationUnavailable, staging.StageError)) as err:
        boundary.launch(['C:\\a.exe'], **kw)
    return err.value


EARLY = {'environment': 'TEMP', 'cwd': 'run_cwd', 'generation': 'generation_unresolved',
         'deadline': 'run_timeout', 'unavailable': 'not available'}


@pytest.mark.parametrize('why', EARLY)
def test_an_early_refusal_gives_the_grant_and_the_pipe_back(tmp_path, why):
    host = Machine()
    rig = Rig()
    authority, boundary, req, _ = launchable(tmp_path, host, transport=rig.transport)
    profile = authority.establish(req).profile
    rig.broker.issue(binding(execution_id=req.execution_id, principal=profile, limits=LIMITS))
    try:
        assert EARLY[why] in str(refused_early(tmp_path, boundary, req, profile, why))
        assert rig.pairs[0].closed and rig.broker.reach(req.execution_id) is None
        assert host.created is None
    finally:
        rig.broker.close()


def confined(tmp_path, host=None, **over):
    """(boundary, launch_confined's arguments) over an established verifier identity."""
    host = host or Machine()
    boundary = make(tmp_path, bindings=host, watchdog=host, **over)
    req = verify_request(tmp_path)
    sid = boundary.derive_sid(req.execution_id)
    for g in req.grants:
        boundary.jobs._part.acl[_key(g.path)] = [(0, sid, MASK[g.access], 3)]
    profile = iso.Isolation(FakeNode(), boundary=boundary,
                            plan=lambda spec: req).establish(req).profile
    env = environment(tmp_path, req.grant_for('scratch').path, req.grant_for('toolchain').path)
    for name in [n for n in env if n.startswith(('ARCHEUS', 'GIT', 'CLAUDE'))]:
        del env[name]
    for name in ('stdin', 'out.log'):
        (tmp_path / name).write_bytes(b'')
    return boundary, dict(cwd=req.workspace, env=env, profile=profile, job='j', timeout=30,
                          stdin_path=str(tmp_path / 'stdin'),
                          out_path=str(tmp_path / 'out.log'))


def test_a_confined_check_never_touches_a_grant(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    host = Machine()
    transport = Transport(host.log)
    boundary, kw = confined(tmp_path, host, transport=transport)
    child = boundary.launch_confined(['C:\\a.exe'], **kw)
    assert child.wait(10) == 0
    kw['env']['TEMP'] = str(tmp_path)
    with pytest.raises(iso.IsolationUnavailable, match='stage'):
        boundary.launch_confined(['C:\\a.exe'], **kw)
    assert not {'reach', 'pair', 'serve', 'revoke', 'close'} & set(host.log)


@pytest.mark.parametrize('timeout', [float('nan'), float('inf')])
def test_a_confined_deadline_that_is_no_number_is_refused_by_name(tmp_path, monkeypatch,
                                                                  timeout):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    host = Machine()
    boundary, kw = confined(tmp_path, host)
    with pytest.raises(iso.IsolationUnavailable, match='run_timeout'):
        boundary.launch_confined(['C:\\a.exe'], **{**kw, 'timeout': timeout})
    assert host.created is None


@pytest.mark.parametrize('fails', ['the run', 'the confined child'])
def test_a_started_child_that_nobody_would_drain_is_ended(tmp_path, monkeypatch, fails):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))

    def program(ends, killed):
        killed.wait(10)
        return 1
    host = Machine(program)
    boundary, kw = confined(tmp_path, host)
    if fails == 'the run':
        def refuse(*a, **k):
            raise OSError('no run')
        monkeypatch.setattr(B, 'AppContainerRun', refuse)
    else:
        kw['stdin_path'] = str(tmp_path / 'absent')
    with pytest.raises(OSError):
        boundary.launch_confined(['C:\\a.exe'], **kw)
    assert host.killed.is_set() and host.profiles == set()
    assert all(f.closed for f in host.parents)


def test_a_confined_check_whose_output_was_given_up_is_no_verdict(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setitem(AppContainerRun.__init__.__kwdefaults__, 'drain_s', 1)

    def program(ends, killed):
        ends.stdout.write(b'checked')
        host.held.append(ends.stderr)
        return 0
    host = Machine(program)
    boundary, kw = confined(tmp_path, host)
    child = boundary.launch_confined(['C:\\a.exe'], **kw)
    assert child.wait(20) == 1
    assert child.fault == 'stream_incomplete: stderr was still held open'


def test_without_bindings_nothing_is_reconciled_or_written(tmp_path):
    boundary = make(tmp_path, bindings=None)
    name = journal(boundary, new_execution_id())
    before = boundary.ledger.journal(name)
    assert boundary.reconcile() == {}
    assert boundary.ledger.journal(name) == before


def test_no_grant_means_no_pipe(tmp_path):
    host = Machine()
    transport = Transport(host.log, address=None)
    authority, boundary, req, _ = launchable(tmp_path, host, transport=transport)
    finish(launch(tmp_path, boundary, authority, req))
    assert 'pair' not in host.log and 'revoke' not in host.log
    assert host.created[0] == ('C:\\a.exe',) and host.extra is None


# ── the relay (fyq1832) ──

def granted(tmp_path, host, **over):
    """(authority, boundary, req, rig): a live grant of this execution on the real transport."""
    rig = Rig()
    authority, boundary, req, _ = launchable(tmp_path, host, transport=rig.transport, **over)
    profile = authority.establish(req).profile
    rig.broker.issue(binding(execution_id=req.execution_id, principal=profile, limits=LIMITS))
    return authority, boundary, req, rig


def start(tmp_path, boundary, req, argv=('C:\\a.exe',)):
    return boundary.launch(list(argv), cwd=req.workspace,
                           env=environment(tmp_path, req.state_dir),
                           profile=iso.profile_name(req.execution_id), job='j', stdin=None,
                           stdout=None, timeout_ms=30000)


@pytest.mark.parametrize('how', ['none given', 'not built', 'not readable', 'writable',
                                 'others write it', 'inside a writable grant'])
def test_a_relay_the_run_cannot_trust_starts_nothing(tmp_path, how):
    host = Machine()
    authority, boundary, req, rig = granted(tmp_path, host)
    sid = boundary.derive_sid(req.execution_id)
    folder = str(tmp_path / 'built-relay')
    if how == 'none given':
        boundary.relay = None
    elif how == 'not built':
        def fail():
            raise iso.IsolationUnavailable('relay_build', 'no compiler')
        boundary.relay = fail
    elif how == 'not readable':
        boundary.jobs._part.acl[_key(folder)] = []
    elif how == 'writable':
        add_relay(tmp_path, boundary, sid, 'rw')
    elif how == 'others write it':
        boundary.jobs._part.acl[_key(folder)].append((0, 'S-1-5-32-545', MASK['rw'], 3))
    else:
        inside = os.path.join(req.workspace, 'relay.exe')
        boundary.relay = lambda: inside
        boundary.jobs._part.acl[_key(req.workspace)] = [(0, sid, MASK['rw'], 3)]
    try:
        with pytest.raises(iso.IsolationUnavailable, match='relay'):
            start(tmp_path, boundary, req)
        assert host.created is None
        assert rig.pairs[0].closed and rig.broker.reach(req.execution_id) is None
    finally:
        rig.broker.close()


def test_a_relay_that_changed_is_not_resumed(tmp_path):
    host = Machine()
    authority, boundary, req, rig = granted(tmp_path, host)

    def changed():
        def fail():
            raise iso.IsolationUnavailable('relay_program', 'its hash differs')
        boundary.relay = fail
    host.at['create_suspended'] = changed
    try:
        with pytest.raises(iso.IsolationUnavailable, match='relay_program'):
            start(tmp_path, boundary, req)
        assert 'resume' not in host.log and host.profiles == set()
    finally:
        rig.broker.close()


@pytest.mark.parametrize('program', ['claude.exe', 'C:\\cli\\claude.cmd', '\\cli\\claude.exe',
                                     'C:claude.exe'])
def test_the_relay_is_given_a_full_exe_or_nothing(tmp_path, program):
    host = Machine()
    authority, boundary, req, rig = granted(tmp_path, host)
    try:
        with pytest.raises(iso.IsolationUnavailable, match='run_program'):
            start(tmp_path, boundary, req, [program])
        assert host.created is None and rig.broker.reach(req.execution_id) is None
    finally:
        rig.broker.close()


def test_a_second_launch_is_refused_and_leaves_the_running_one_its_grant(tmp_path):
    def program(ends, killed):
        killed.wait(10)
        return 1
    host = Machine(program)
    authority, boundary, req, rig = granted(tmp_path, host)
    before = set(threading.enumerate())
    try:
        run = start(tmp_path, boundary, req)
        with pytest.raises(iso.IsolationUnavailable, match='launch_running'):
            start(tmp_path, boundary, req)
        assert rig.broker.reach(req.execution_id) and not rig.pairs[0].closed
        run.cancel('done')
        for t in set(threading.enumerate()) - before:
            t.join(10)
    finally:
        rig.broker.close()
