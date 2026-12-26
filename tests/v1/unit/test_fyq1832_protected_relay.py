"""A protected run from the manager's broker grant to the relay (fyq1832). Every Windows call is
a fake; the relay's side of the pipe is `test_pipe_channel.Relay`."""
import contextlib
import json
import logging
import os
import threading
from dataclasses import replace
from types import SimpleNamespace

import pytest

from archeus.api import origin
from archeus.core.application import executions as X
from archeus.core.domain import entities, ids
from archeus.core.execution import manager as M
from archeus.harnesses import base
from archeus.infra.paths import ExecPaths, archeus_home
from archeus.node import appcontainer_run, mxc, mxc_ledger, mxc_native
from archeus.node import broker as B
from archeus.node import isolation as iso
from archeus.node import pipe_channel as wire

from .test_appcontainer_boundary import (Jobs, Machine, Sink, environment, granted, make,
                                         no_process_lookup, verify_request)  # noqa: F401
from .test_appcontainer_grants import Writer, built_relay, raising
from .test_broker_gaps import MODEL, request
from .test_gaps_core_application_executions import _row, _world
from .test_pins_core_execution_manager import _collect_rig, _kw
from .test_pipe_transport import Pair, Rig
from .test_pv20_isolation import FakeNode, _staged_hook, new_execution_id


def brokered_run(tmp_path, program):
    host = Machine(program)
    authority, boundary, req, rig = granted(tmp_path, host)
    launched = boundary.launch(['C:\\a.exe'], cwd=req.workspace,
                               env=environment(tmp_path, req.state_dir),
                               profile=authority.record(req.execution_id).profile, job='j',
                               stdin=None, stdout=None, timeout_ms=20000)
    launched.process.attach(Sink(), lambda size: b'')
    return launched, rig


@pytest.fixture
def short_drain(monkeypatch):
    monkeypatch.setitem(appcontainer_run.AppContainerRun.__init__.__kwdefaults__, 'drain_s', 0.3)


def test_a_pipe_that_ends_while_the_run_goes_on_ends_the_run(tmp_path, short_drain):
    def program(ends, killed):
        killed.wait(20)
        return 1
    run, rig = brokered_run(tmp_path, program)
    before = set(threading.enumerate())
    try:
        rig.pairs[0].server.close()         # the far side is gone; nobody revoked anything
        with pytest.raises(mxc_native.MxcUnavailable, match='pipe'):
            run.wait()
        assert 'pipe' in run.launch.end_state['reason']
    finally:
        rig.broker.close()
    for t in set(threading.enumerate()) - before:
        t.join(10)


def test_a_pipe_that_ends_because_the_relay_exits_is_no_failure(tmp_path, short_drain):
    holder, ready = {}, threading.Event()

    def program(ends, killed):
        ready.wait(10)
        holder['rig'].pairs[0].server.close()
        threading.Event().wait(0.1)
        return 0
    run, holder['rig'] = brokered_run(tmp_path, program)
    ready.set()
    try:
        assert run.wait() == 0
        assert run.launch.end_state['state'] == mxc_ledger.DEAD_CLEAN
    finally:
        holder['rig'].broker.close()


PRINCIPAL = 'archeus.exec.e1'


def _ended_with(exit_code=250, *, asks=False, isolated=True, restarted=False, brokered=True,
                **over):
    """What `_collect` tells `record_end` about a process whose grant was asked, or was not."""
    m, e, p = _collect_rig(isolated=isolated, exit_code=exit_code, **over)
    rig = Rig()
    try:
        token, endpoint, _ = rig.issue()
        e.broker_token_hash = B.digest(token) if brokered else None
        if asks:
            row = rig.broker.serve(request(token=token), lambda data: None, PRINCIPAL, endpoint)
            assert row['status'] == 200
        rig.broker.revoke('e1')             # the launch's ending revokes before Core collects
        m.broker = Rig().broker if restarted else rig.broker
        m._collect(e, p, base.ProcStatus('exited', exit_code))
    finally:
        rig.broker.close()
    return _kw(m, 'record_end')[0]


@pytest.mark.parametrize('over, failed', [
    ({}, True), ({'exit_code': 1}, False), ({'brokered': False}, False),
    ({'isolated': False}, False), ({'asks': True}, False), ({'restarted': True}, False)])
def test_the_relay_that_could_not_run_the_cli_is_a_start_that_failed(over, failed):
    assert _ended_with(**over).get('start_failed', False) is failed


@pytest.mark.parametrize('failure, stop, charged', [(None, None, True), ('limit', 'limit', False)])
def test_an_exit_250_after_a_request_is_the_attempts_own_end(failure, stop, charged):
    told = _ended_with(asks=True, failure=failure)
    db, user, system, k = _world(process_seq=1, isolated=True, account_id=ids.new_id('account'))
    try:
        db.writer.execute(X.record_end, dict(told, actor=system, execution_id=k['eid']))
        e = _row(db, entities.Execution, k['eid']).entity
        assert (e.state, e.stop_reason, e.charged, e.summary) == (
            'ENDED_ERROR', stop, charged, 'the report')
    finally:
        db.close()


@pytest.mark.parametrize('output', [True, False])
def test_a_start_that_failed_at_its_exit_spends_no_attempt(output):
    db, user, system, k = _world('STARTING', process_seq=1, isolated=True)
    try:
        db.writer.execute(X.record_end, {'actor': system, 'execution_id': k['eid'],
                                         'exit_code': 250, 'isolated': True,
                                         'start_failed': True, 'output': output})
        e = _row(db, entities.Execution, k['eid']).entity
        assert (e.state, e.stop_reason, e.charged) == ('ENDED_ERROR', 'spawn', False)
        assert 'relay' in e.summary
        assert _row(db, entities.Task, k['tid']).entity.state == 'READY'
    finally:
        db.close()


def test_a_verifier_is_granted_no_relay(tmp_path):
    boundary = make(tmp_path, writer=object(), transport=Rig().transport,
                    relay=lambda: str(tmp_path / 'built-relay' / 'relay.exe'))
    applied = []
    boundary.grant_log.apply = lambda key, sid, grants: applied.extend(grants)
    req = verify_request(tmp_path)
    boundary.apply_grants(req, boundary.derive_sid(req.execution_id))
    assert applied == list(req.grants)


# ── the whole path ──

HANDLE, PROGRAM = 987654321, 'C:\\cli\\claude.exe'


class CountingPair(Pair):
    """PipePair's contract: the handles go once, however often `close` is called."""
    released, _gone = 0, False

    @contextlib.contextmanager
    def client(self):
        with super().client():
            yield HANDLE

    def close(self):
        if not self._gone:              # the channel may have closed the stream already
            self._gone, self.released = True, self.released + 1
        super().close()


class CountingRig(Rig):
    def open(self, name):
        self.pairs.append(CountingPair(name))
        return self.pairs[-1]


class Child(Machine):
    """The child waits for `go`, so that the pipe is used while it runs."""
    root = 'root'

    def __init__(self):
        self.go = threading.Event()

        def program(ends, killed):
            for _ in range(2000):       # until the test says so, or the Job is ended
                if self.go.wait(0.01):
                    return 0
                if killed.is_set():
                    break
            return 1
        super().__init__(program)

    def create_profile(self, name):
        sid, _ = super().create_profile(name)
        return sid, self.root


class Path:
    """Core's side of one protected execution: everything is the product's own but the Windows
    calls (bindings, Job, access list, writer, pipe handles) and the two folders it derives."""

    def __init__(self, tmp_path, monkeypatch):
        self.tmp = tmp_path
        system = tmp_path / 'Windows'
        (system / 'System32').mkdir(parents=True)
        self.rows = {'SystemRoot': str(system), 'windir': str(system), 'SystemDrive': 'C:',
                     'ComSpec': str(system / 'System32' / 'cmd.exe')}
        monkeypatch.setattr(base, '_WINDOWS', True)
        monkeypatch.setattr(base, '_windows_rows', lambda banned: dict(self.rows))
        self.eid = new_execution_id()
        self.paths = ExecPaths(self.eid)
        os.makedirs(self.paths.work)
        self.hook = _staged_hook(tmp_path)
        self.relay = built_relay()
        self.host, self.jobs = Child(), Jobs()
        self.writer = Writer(self.jobs, tmp_path)
        self.rig = CountingRig(upstream_of=lambda account: B.Upstream('https://api.example.com'))
        self.grants_closed = []
        close = self.rig.transport.close
        self.rig.transport.close = lambda end: (self.grants_closed.append(end), close(end))
        self.boundary = make(tmp_path, bindings=self.host, watchdog=self.host, jobs=self.jobs,
                             writer=self.writer, transport=self.rig.transport,
                             relay=lambda: self.relay, timeout_ms=30000)
        self.authority = iso.Isolation(FakeNode(), boundary=self.boundary, plan=self.plan)
        self.manager = M.ExecutionManager.__new__(M.ExecutionManager)
        self.manager.broker, self.manager._do = self.rig.broker, lambda *a, **k: None
        self.execution = SimpleNamespace(id=self.eid, harness_id='claude_code',
                                         account_id='acc_1', route_decision_id='rte_1',
                                         model=MODEL)

    def plan(self, spec):
        """The production plan; its broker row alone is empty today."""
        return replace(iso.default_plan(spec), broker=self.rig.broker.reach(self.eid))

    def start(self, program=PROGRAM):
        account = SimpleNamespace(entity=SimpleNamespace(auth_kind='api_key'))
        self.brk = self.manager._broker_grant(self.execution, account, 1)
        self.token = self.brk[0]
        spec = base.ExecutionSpec(
            execution_id=self.eid, prompt='go', workdir=self.paths.work,
            env=dict(base.CAPABILITY_ENV, ARCHEUS_HOOK_TOKEN='hook_t'),
            hook_settings=self.hook, broker=base.BrokerLaunch(self.token))
        with open(self.settings(), 'w', encoding='utf-8') as f:
            f.write('{}')
        spec = replace(spec, isolation=self.authority.request_for(spec))
        return base.spawn(spec, [program, '-p'])

    def settings(self):
        os.makedirs(self.paths.res, exist_ok=True)
        return os.path.join(self.paths.res, 'settings.json')

    def end(self):
        """What the manager does once an execution is over, started or not."""
        self.manager._revoke_broker(self.execution, self.brk)
        self.authority.teardown(self.eid, reason='ended')

    def given_back_once(self):
        # that a pipe's handles close once however often is PipePair's own contract
        assert [p.released for p in self.rig.pairs] == [1] and self.rig.pairs[0].lent <= 1
        assert len(self.grants_closed) == 1 and self.rig.broker.reach(self.eid) is None
        applied = [(path, sid) for path, sid, _ in self.writer.applied]
        # each once; a write that failed was logged first, so it is taken off too
        removed = self.writer.removed
        assert set(applied) <= set(removed) and len(set(removed)) == len(removed)
        assert len(set(applied)) == len(applied)
        assert not [e for entries in self.jobs.acl.values() for e in entries]
        assert self.host.profiles == set()
        made = self.host.log.count('create_profile') - (self.host.fail == 'create_profile')
        assert self.host.log.count('delete_profile') == made
        assert not os.path.exists(os.path.join(str(self.tmp / 'ledger'), self.eid + '.grants'))

    def leaks(self, *texts):
        """The secrets found in what Core wrote down or said."""
        said = [str(t).encode() for t in texts]
        for folder, _, names in os.walk(self.tmp):
            for name in names:
                with open(os.path.join(folder, name), 'rb') as f:
                    said.append(f.read())
        secrets_ = (self.token, str(HANDLE), os.path.join(self.host.root, 's'))
        return [s for s in secrets_ if any(s.encode() in text for text in said)]


@pytest.fixture
def path(tmp_path, monkeypatch):
    before = set(threading.enumerate())
    p = Path(tmp_path, monkeypatch)
    yield p
    p.host.go.set()
    p.host.killed.set()
    p.rig.broker.close()
    for t in set(threading.enumerate()) - before:
        t.join(10)
    assert set(threading.enumerate()) <= before


def test_a_protected_run_starts_the_relay_and_reaches_the_broker_through_it(path, caplog):
    caplog.set_level(logging.DEBUG)
    handle, child = path.start()
    paths, runtime = path.paths, os.path.dirname(path.hook[0])
    program, env, cwd, _sid = path.host.created
    assert program == (path.relay, str(HANDLE), os.path.join('root', 's'), PROGRAM, '-p')
    assert cwd == paths.work
    home_drive, home_path = os.path.splitdrive(paths.home)
    assert env == dict(
        path.rows, **{k: v for k, v in base.CAPABILITY_ENV.items() if v is not None},
        TEMP=paths.tmp, TMP=paths.tmp, CLAUDE_CONFIG_DIR=paths.config, USERPROFILE=paths.home,
        HOME=paths.home, APPDATA=os.path.join(paths.home, 'AppData', 'Roaming'),
        LOCALAPPDATA=os.path.join(paths.home, 'AppData', 'Local'), HOMEDRIVE=home_drive,
        HOMEPATH=home_path, ARCHEUS_EXECUTION_ID=path.eid, ARCHEUS_HOME=archeus_home(),
        ARCHEUS_HOOK_TOKEN='hook_t', GIT_CONFIG_NOSYSTEM='1',
        PATH=os.pathsep.join([runtime,
                              os.path.join(path.rows['SystemRoot'], 'System32')]),
        ANTHROPIC_BASE_URL=base.CLOSED_BASE_URL, ANTHROPIC_AUTH_TOKEN=path.token,
        CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC='1')
    # the handle list: the pipe, lent once, beside the three streams the creation makes itself
    assert path.host.extra == HANDLE and path.rig.pairs[0].lent == 1
    assert (os.path.dirname(path.relay), 'rx') in [(p, a) for p, _, a in path.writer.applied]

    pipe = path.rig.pairs[0].server
    pipe.ask(1, request(token=env['ANTHROPIC_AUTH_TOKEN']).read())
    answer, how = pipe.answer(1)
    assert answer.split(b'\r\n')[0].split()[1] == b'200' and how == wire.END

    path.host.go.set()
    assert child.wait(20) == 0 and child.fault is None
    path.end()
    path.given_back_once()
    assert len(path.writer.removed) == len(path.writer.applied)
    assert path.leaks(caplog.text) == []


def test_a_lost_pipe_reaches_the_manager_as_the_childs_end(path, monkeypatch):
    monkeypatch.setitem(appcontainer_run.AppContainerRun.__init__.__kwdefaults__, 'drain_s', 0.3)
    _handle, child = path.start()
    path.rig.pairs[0].server.close()
    assert child.wait(20) == 1 and 'pipe' in str(child.fault)
    path.end()
    assert path.rig.pairs[0].released == 1 and len(path.grants_closed) == 1
    assert path.host.profiles == set()
    # as after any faulted run: `Isolation` cannot tell that the process is gone while it holds
    # the child, so the access entries stay, under quarantine
    record = path.authority.record(path.eid)
    assert (record.state, record.reason) == ('quarantined', 'process_unverified')
    assert path.writer.removed == []


def _writer_refuses(path):
    path.writer.on_apply = raising(OSError('write'), at=2)


def _relay_changed(path):
    with open(path.relay, 'ab') as f:
        f.write(b'!')


def _serve_refuses(path):
    def refuse(*a):
        raise B.BrokerUnavailable('refused')
    path.rig.transport.serve = refuse


def _long_home(path):
    path.host.root = 'x' * 200


def _fails_at(step):
    return lambda path: setattr(path.host, 'fail', step)


REFUSALS = {
    'an access entry': _writer_refuses, 'the relay': _relay_changed,
    'serving the pipe': _serve_refuses, 'the socket path': _long_home,
    **{step: _fails_at(step)
       for step in ('create_profile', 'create_suspended', 'is_in_job', 'resume')},
    'the program': None,
}
#: what each refusal says, so that none passes on another one's account
SAID = {'an access entry': 'grant_write', 'the relay': 'relay_program',
        'serving the pipe': 'launch_failed (BrokerUnavailable)', 'the socket path': 'socket_path',
        'create_profile': 'create_profile', 'create_suspended': 'create_suspended',
        'is_in_job': 'is_in_job', 'resume': 'resume', 'the program': 'run_program'}


@pytest.mark.parametrize('step', REFUSALS)
def test_a_refusal_at_any_step_gives_everything_back_once(path, caplog, step):
    caplog.set_level(logging.DEBUG)
    if REFUSALS[step]:
        REFUSALS[step](path)
    with pytest.raises(base.SpawnFailed) as err:
        path.start(PROGRAM if step != 'the program' else 'C:\\cli\\claude.cmd')
    assert 'resume' not in path.host.log or step == 'resume'
    assert SAID[step] in str(err.value), str(err.value)
    path.end()
    path.given_back_once()
    assert path.leaks(caplog.text, err.value) == []


def test_no_switch_is_open():
    assert (iso.PRODUCTION_DISPATCH_ENABLED, iso.A4_ENFORCED, mxc.NATIVE_RUN_ENABLED,
            B.BROKER_DISPATCH_ENABLED, origin.ORIGIN_ENFORCEMENT_ENABLED) == (False,) * 5
    with open(os.path.join(os.path.dirname(iso.__file__), 'mxc_pins.json'),
              encoding='utf-8') as f:
        pins = json.load(f)
    assert (pins['claude_code']['version'], pins['claude_code']['files'],
            pins['mxc_sdk']['files'], pins['policy_schema']['path']) == (
        'UNSET', {'claude.exe': 'UNSET'},
        {'bin/x64/wxc-exec.exe': 'UNSET', 'package.json': 'UNSET'}, 'UNSET')
