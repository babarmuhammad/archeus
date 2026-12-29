# ruff: noqa: F811  (the imported candidate/quiet_core fixtures are taken as arguments)
"""The protected Core `activate_pv20` assembles (fyq1844, ADR-0054). Every native part is a
fake; the relay's side of the pipe is `test_pipe_channel.Relay`."""
import json
import logging
import os
import threading
from dataclasses import replace
from types import SimpleNamespace

import pytest

from archeus.core import pv20
from archeus.harnesses import base
from archeus.infra.paths import ExecPaths
from archeus.node import appcontainer_boundary, mxc_ledger, pipe_transport, relay_build
from archeus.node import broker as B
from archeus.node import isolation as iso
from archeus.node import pipe_channel as wire

from .test_appcontainer_boundary import no_process_lookup  # noqa: F401
from .test_appcontainer_grants import built_relay, raising
from .test_broker_gaps import MODEL, UPSTREAM_KEY, Resp, request
from .test_fyq1832_protected_relay import HANDLE, PROGRAM
from .test_pv20_activate import (RunningHost, assert_closed, candidate, layout,  # noqa: F401
                                  quiet_core)
from .test_pv20_isolation import _staged_hook, new_execution_id, os_tripwire  # noqa: F401


class TickingHost(RunningHost):
    """The watchdog host runs as its own process does: it ticks while the Core is up."""

    def __init__(self, host, events):
        super().__init__(host, events)
        self.over = threading.Event()

        def run():
            while not self.over.wait(0.01):
                host.tick()
        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()

    def close(self):
        self.over.set()
        self.thread.join(10)
        super().close()


class Protected:
    """One execution on the activated Core, from the manager's grant on."""

    def __init__(self, candidate, tmp_path, monkeypatch):
        self.c, self.tmp = candidate, tmp_path
        system = tmp_path / 'Windows'
        (system / 'System32').mkdir(parents=True)
        rows = {'SystemRoot': str(system), 'windir': str(system), 'SystemDrive': 'C:',
                'ComSpec': str(system / 'System32' / 'cmd.exe')}
        monkeypatch.setattr(base, '_WINDOWS', True)
        monkeypatch.setattr(base, '_windows_rows', lambda banned: dict(rows))
        candidate.host.root = 'root'
        self.hook = _staged_hook(tmp_path)
        self.eid = new_execution_id()
        self.paths = ExecPaths(self.eid)
        os.makedirs(self.paths.work)
        bindings = replace(candidate.args['bindings'],
                           start_host=lambda host, **kw: TickingHost(host, candidate.events))
        self.core = candidate.activate(
            bindings=bindings,
            plan=lambda spec: replace(iso.default_plan(spec),
                                      broker=self.core.pv20.broker.reach(self.eid)),
            broker_options=dict(candidate.args['broker_options'],
                                credentials=lambda binding: {'x-api-key': UPSTREAM_KEY},
                                upstream_of=lambda account: B.Upstream('https://api.example.com'),
                                resolve=lambda h, p: ['93.184.216.34'],
                                send=lambda *a: Resp(chunks=[b'{"ok":1}'])))
        self.core.start()
        self.manager = self.core.manager
        self.authority = self.manager.node.isolation
        self.grants_closed = []
        transport = self.core.pv20.broker.transport
        close = transport.close
        transport.close = lambda end: (self.grants_closed.append(end), close(end))
        self.execution = SimpleNamespace(id=self.eid, harness_id='claude_code',
                                         account_id='acc_1', route_decision_id='rte_1',
                                         model=MODEL)

    def start(self):
        account = SimpleNamespace(entity=SimpleNamespace(auth_kind='api_key'))
        assert self.authority.requested(self.eid, SimpleNamespace(id='claude_code')) is True
        self.brk = self.manager._broker_grant(self.execution, account, 1)
        self.token = self.brk[0]
        spec = base.ExecutionSpec(
            execution_id=self.eid, prompt='go', workdir=self.paths.work,
            env=dict(base.CAPABILITY_ENV, ARCHEUS_HOOK_TOKEN='hook_t'),
            hook_settings=self.hook, broker=base.BrokerLaunch(self.token))
        os.makedirs(self.paths.res, exist_ok=True)
        with open(os.path.join(self.paths.res, 'settings.json'), 'w', encoding='utf-8') as f:
            f.write('{}')
        spec = replace(spec, isolation=self.authority.request_for(spec))
        return base.spawn(spec, [PROGRAM, '-p'])

    def end(self):
        self.manager._revoke_broker(self.execution, self.brk)
        return self.authority.teardown(self.eid, reason='ended')

    def held(self):
        """(grant live, pipe revokes, pipe lends, profiles standing, profile deletions,
        access entries removed, Jobs closed)"""
        pair, = self.c.pairs
        return (self.core.pv20.broker.reach(self.eid) is not None, len(self.grants_closed),
                pair.lent, len(self.c.host.profiles),
                self.c.host.log.count('delete_profile'), len(self.c.writer.removed),
                len(self.c.jobs.closed))

    def entries(self):
        return [e for listed in self.c.jobs.acl.values() for e in listed]

    def log_file(self):
        return os.path.join(str(self.c.args['ledger_dir']), self.eid + '.grants')


@pytest.fixture
def protected(candidate, quiet_core, tmp_path, monkeypatch):
    before = set(threading.enumerate())
    p = Protected(candidate, tmp_path, monkeypatch)
    yield p
    candidate.host.go.set()
    candidate.host.killed.set()
    p.core.stop()
    for t in set(threading.enumerate()) - before:
        t.join(10)


# ── (a) what is assembled ──

def test_activation_assembles_the_appcontainer_boundary_and_its_pipe_broker(candidate):
    core = candidate.activate()           # `socket.listen` raises: nothing listens
    boundary = core.pv20.node.isolation.boundary
    assert type(boundary) is appcontainer_boundary.AppContainerBoundary
    assert type(core.pv20.broker.transport) is pipe_transport.PipeTransport
    assert boundary.transport.broker is core.pv20.broker
    assert boundary.grant_log.writer is candidate.writer
    assert boundary.grant_log.root == os.path.normcase(os.path.realpath(
        candidate.args['ledger_dir']))
    assert boundary.available() is True
    assert candidate.builds == [1]        # the relay: built now, not at the first run
    assert os.path.basename(boundary.relay()) == relay_build.PROGRAM
    assert candidate.pairs == [] and candidate.writer.applied == []


# ── (b) the whole path ──

def test_a_protected_execution_goes_from_the_grant_to_the_creation_call_and_back(
        protected, caplog):
    caplog.set_level(logging.DEBUG)
    c = protected.c
    _handle, child = protected.start()
    program, _env, cwd, _sid = c.host.created
    relay = protected.core.pv20.node.isolation.boundary.relay()
    assert program[:2] == (relay, str(HANDLE)) and program[3:] == (PROGRAM, '-p')
    assert cwd == protected.paths.work and c.host.extra == HANDLE
    pipe = c.pairs[0].server
    pipe.ask(1, request(token=protected.token).read())
    answer, how = pipe.answer(1)
    assert answer.split(b'\r\n')[0].split()[1] == b'200' and how == wire.END
    c.host.go.set()
    assert child.wait(20) == 0 and child.fault is None
    protected.end()
    given = protected.held()
    applied = [(path, sid) for path, sid, _ in c.writer.applied]
    assert given == (False, 1, 1, 0, 1, len(applied), 1) and applied
    assert sorted(c.writer.removed) == sorted(applied) and len(set(applied)) == len(applied)
    assert protected.entries() == [] and not os.path.exists(protected.log_file())
    assert c.builds == [1]                # found once, checked at each use
    protected.core.stop()
    assert protected.held() == given      # the close gives nothing back a second time
    assert c.events == ['host_started', 'broker_closed', 'host_closed']
    for secret in (protected.token, str(HANDLE), os.path.join(c.host.root, 's')):
        assert secret not in caplog.text
        assert json.dumps(secret)[1:-1] not in caplog.text


def test_a_relay_changed_after_the_activation_starts_nothing(protected):
    with open(protected.core.pv20.node.isolation.boundary.relay(), 'ab') as f:
        f.write(b'!')
    with pytest.raises(base.SpawnFailed, match='relay_program'):
        protected.start()
    assert protected.c.builds == [1] and 'resume' not in protected.c.host.log
    protected.end()
    assert protected.entries() == []


def test_closing_over_a_running_child_ends_it_and_keeps_what_it_may_resume_with(protected):
    _handle, child = protected.start()
    protected.core.stop()
    assert child.wait(20) == 1
    live, revoked, _lent, profiles, deleted, _removed, jobs = protected.held()
    assert (live, revoked, profiles, deleted, jobs) == (False, 1, 0, 1, 1)
    assert protected.c.pairs[0].closed
    # the record is what a resume runs under (owner 117), so its entries and their log stay
    assert protected.authority.record(protected.eid).state == 'established'
    assert os.path.exists(protected.log_file())


def test_closing_removes_the_entries_a_run_that_ended_still_owes(protected, monkeypatch):
    c = protected.c
    _handle, child = protected.start()
    c.host.go.set()
    assert child.wait(20) == 0
    c.writer.on_remove = raising(OSError('busy'), at=1)
    protected.end()                                     # one folder would not give its entry
    assert protected.authority.record(protected.eid).state == 'quarantined'
    assert protected.entries() and os.path.exists(protected.log_file())
    order = []
    remove = c.writer.remove
    monkeypatch.setattr(c.writer, 'remove',
                        lambda *a: (order.append(list(c.events)), remove(*a)))
    protected.core.stop()
    assert protected.entries() == [] and not os.path.exists(protected.log_file())
    # after the grants are revoked and before the watchdog goes
    assert order == [['host_started', 'broker_closed']]
    assert c.events[-1] == 'host_closed'


def test_a_removal_that_fails_at_close_keeps_its_row_and_the_close_goes_on(protected):
    c = protected.c
    _handle, child = protected.start()
    c.host.go.set()
    assert child.wait(20) == 0
    path = protected.paths.work

    def stuck(folder):
        if os.path.normcase(folder) == os.path.normcase(path):
            raise OSError('busy')
    c.writer.on_remove = stuck
    protected.end()
    root = c.args['ledger_dir']
    protected.core.stop()
    assert os.path.exists(protected.log_file())
    assert c.events[-1] == 'host_closed'
    assert not [p for p in os.listdir(root) if p.startswith('tmp')]     # the private folder


def test_a_stuck_establishment_does_not_hang_the_close(candidate, monkeypatch):
    authority = candidate.activate().pv20.node.isolation
    monkeypatch.setattr(iso, 'EXIT_WAIT_S', 0.05)
    read = []
    monkeypatch.setattr(type(authority.boundary), 'grant_logs',      # looked up on the type
                        lambda self: read.append(1) or ([], []))
    held, release = threading.Event(), threading.Event()

    def stuck():
        with authority._lock:
            held.set()
            release.wait(10)
    worker = threading.Thread(target=stuck, daemon=True)
    worker.start()
    try:
        assert held.wait(5)
        closer = threading.Thread(target=authority.release_ended_grants, daemon=True)
        closer.start()
        closer.join(5)
        assert not closer.is_alive() and read == []
    finally:
        release.set()
        worker.join(5)


# ── (c) a part that fails while the Core is built ──

def _nothing_left(candidate):
    assert candidate.events == [] and candidate.pairs == []
    assert not candidate.args['ledger_dir'].exists()
    assert pv20._claimed == set()
    assert_closed()


@pytest.mark.parametrize('part', ['appcontainer', 'writer', 'open_pair', 'relay', 'origin_api'])
def test_a_missing_part_is_refused_before_anything_is_made(candidate, part):
    bindings = replace(candidate.args['bindings'], **{part: None})
    with pytest.raises(pv20.ActivationRefused) as caught:
        candidate.activate(bindings=bindings)
    assert caught.value.reason == 'backend_unavailable'
    assert candidate.builds == []
    _nothing_left(candidate)


@pytest.mark.parametrize('part', ['appcontainer', 'writer', 'origin_api', 'jobs'])
def test_a_part_that_answers_nothing_is_refused_before_anything_is_made(candidate, part):
    bindings = replace(candidate.args['bindings'], **{part: lambda: None})
    with pytest.raises(pv20.ActivationRefused) as caught:
        candidate.activate(bindings=bindings)
    assert caught.value.reason == 'backend_unavailable'
    assert candidate.builds == []
    _nothing_left(candidate)


def _no_compiler():
    raise iso.IsolationUnavailable('relay_compiler', 'none on this PC')


def _changed_relay():
    program = built_relay()
    with open(program, 'ab') as f:
        f.write(b'!')
    return program


@pytest.mark.parametrize('relay', [_no_compiler, _changed_relay, lambda: None])
def test_a_relay_that_cannot_be_had_refuses_with_its_own_reason(candidate, relay):
    bindings = replace(candidate.args['bindings'], relay=relay)
    with pytest.raises(pv20.ActivationRefused) as caught:
        candidate.activate(bindings=bindings)
    assert str(caught.value) == caught.value.reason == 'relay_unavailable'
    _nothing_left(candidate)


# ── (d) what a killed Core left ──

def test_what_a_killed_core_left_is_taken_back_before_a_new_run_and_a_live_one_is_not(
        candidate, quiet_core, tmp_path, monkeypatch):
    root = candidate.args['ledger_dir']
    root.mkdir()
    ledger = mxc_ledger.Ledger(root)
    host, writer = candidate.host, candidate.writer
    # what the killed Core wrote: a journal with no completion, and each run's entries
    left = appcontainer_boundary.AppContainerBoundary(
        bindings=host, jobs=candidate.jobs, ledger=ledger, writer=writer,
        process_reader=lambda pid: None, watchdog=host)
    dead, live = new_execution_id(), new_execution_id()
    sids = {}
    for eid in (dead, live):
        sids[eid] = left.derive_sid(eid)
        left.grant_log.apply(eid, sids[eid], layout(tmp_path, eid).grants)
    name = mxc_ledger.journal_name(dead, 1)
    digest = '0' * 64
    ledger.append(name, 'intent', requested_policy_digest=digest, planned=[], applied=[],
                  observed={})
    ledger.append(name, 'ownership', pid=4242, create_time=7, requested_policy_digest=digest,
                  applied=[], observed={},
                  owned=['appcontainer-profile:' + iso.profile_name(dead)])

    core = candidate.activate()
    core.start()
    running = SimpleNamespace(id=live)
    monkeypatch.setattr(core.manager, '_read', lambda: ([running], {}))
    monkeypatch.setitem(core.manager._procs, live, object())       # adopted: left to the pass
    monkeypatch.setattr(core.manager, '_adopt_orphans', lambda rows: None)
    assert core.manager.booted is False
    core.manager.boot()
    core.manager._procs.clear()
    assert core.manager.booted is True         # no run is started before this
    held = {e[1] for listed in candidate.jobs.acl.values() for e in listed}
    assert held == {sids[live]}
    assert not (root / (dead + '.grants')).exists() and (root / (live + '.grants')).exists()
    assert core.manager.node.isolation._reconciled == {name: mxc_ledger.DEAD_CLEAN}


# ── (e) nothing is switched on ──

def test_an_activation_leaves_every_switch_closed(candidate):
    candidate.activate().stop()
    assert_closed()
