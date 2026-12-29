# ruff: noqa: F811  (the imported fixtures are taken as arguments)
"""fyq1845, two faults the protected room would show: a child that ends before the watchdog
host looked once, and a confined check due before the boot sweep. Every native part is a fake;
the host is the class, ticked by the test's own fake sleep, never a process or a thread."""
import time
from types import SimpleNamespace

import pytest

from archeus.core import runtime
from archeus.core.verification import worker
from archeus.node import isolation
from archeus.node import mxc_heartbeat as hb
from archeus.node import mxc_watchdog as wd
from archeus.node import mxc_ledger
from archeus.node import mxc_watchdog_host as host_mod

from ..integration.test_verification import (_Confined, _imported, _node, _row, _vs, core,  # noqa: F401
                                             pump, toolchain)
from .test_appcontainer_launch import JOURNAL, Child, Fake, make, rows
from .test_fyq1844_protected_core import candidate, quiet_core  # noqa: F401

CORE = (900, 9000)
OTHER = 'other-p1'
MAX_AGE = 2.0


class Room:
    """Core's proxy and the host over one real channel and ledger. `host_does` is what the
    host does while Core sleeps: 'tick' as it should, 'publish' (alive, reads nothing) or
    nothing at all."""

    def __init__(self, tmp_path, monkeypatch, **proxy_kw):
        monkeypatch.setattr(hb, 'HEARTBEAT_ENABLED', True)
        self.now, self.slept, self.host_does = 100.0, 0, 'tick'
        self.ledger = mxc_ledger.Ledger(str(tmp_path / 'ledger'))
        self.alive = {CORE[0]: CORE[1], Child.pid: Child.create_time, 77: 8}
        self.host = host_mod.WatchdogHost(
            channel=hb.Channel(tmp_path / 'chan'), clock=self.clock, deadline_s=60.0, core=CORE,
            identity_reader=self.alive.get, terminate=lambda pid, create_time: True,
            engage_sentinel=lambda: True, journals=self.ledger.journals)
        self.proxy = hb.WatchdogProxy(hb.Channel(tmp_path / 'chan'), self.clock,
                                      max_age_s=MAX_AGE, **proxy_kw)
        monkeypatch.setattr(time, 'sleep', self.sleep)
        self.host.tick()

    def clock(self):
        return self.now

    def sleep(self, seconds):
        self.slept += 1
        self.now += seconds
        if self.host_does == 'tick':
            self.host.tick()
        elif self.host_does == 'publish':
            self.host.channel.write_status(self.host.report())

    def other(self):
        """Another launch of this Core, journalled and registered."""
        digest = '0' * 64
        self.ledger.append(OTHER, 'intent', requested_policy_digest=digest, planned=[],
                           applied=[], observed={})
        self.ledger.append(OTHER, 'ownership', pid=77, create_time=8,
                           requested_policy_digest=digest, applied=[], observed={}, owned=[])
        self.proxy.record({'execution_id': OTHER, 'pid': 77, 'create_time': 8, 'job_ref': 'j0'})

    def launch(self, tmp_path, fake=None):
        """A started launch whose registration the host has not read yet."""
        fake = fake or Fake()
        launch = make(tmp_path, fake, self.ledger, watchdog=self.proxy)
        launch.start(job='job')
        return launch


@pytest.fixture
def room(tmp_path, monkeypatch):
    return Room(tmp_path, monkeypatch)


def end(launch):
    assert launch.wait(1) == 0
    return [r['op'] for r in rows(launch)], [r.get('reason') for r in rows(launch)][-1]


@pytest.mark.parametrize('code', [0, 250])
def test_a_child_gone_before_the_first_tick_ends_clean_and_the_host_stands_down(
        room, tmp_path, monkeypatch, code):
    fake = Fake()
    fake.wait = lambda proc, timeout: code
    launch = room.launch(tmp_path, fake)
    assert launch.wait(1) == code
    assert [r['op'] for r in rows(launch)] == ['intent', 'ownership', 'disposal', 'completion']
    room.host.tick()
    assert room.host.state() == wd.STOOD_DOWN and room.host.report()['rejected'] == {}


def test_a_clean_end_after_an_earlier_one_stood_the_host_down_waits_too(room, tmp_path):
    room.other()
    room.host.tick()
    room.proxy.stand_down('over')
    room.host.tick()
    assert room.host.state() == wd.STOOD_DOWN
    ops, _ = end(room.launch(tmp_path))
    assert ops[-1] == 'completion'


def test_a_clean_end_is_not_recorded_until_a_host_holding_another_launch_holds_this_one(
        room, tmp_path, monkeypatch):
    room.other()
    room.host.tick()
    launch = room.launch(tmp_path)
    held = []
    complete = room.ledger.complete

    def completing(*args):
        held.extend(room.host.report()['recorded'])
        return complete(*args)
    monkeypatch.setattr(room.ledger, 'complete', completing)
    ops, _ = end(launch)
    assert ops[-1] == 'completion' and held == [OTHER, JOURNAL]
    # a watch two launches share is nobody's to stand down
    assert room.host.state() == wd.ARMED


def quarantined(launch, why):
    ops, reason = end(launch)
    assert ops == ['intent', 'ownership', 'quarantine']
    assert why in reason, reason


@pytest.mark.parametrize('other', [False, True])
def test_a_live_host_that_never_reads_the_launch_is_waited_for_a_bounded_time(
        room, tmp_path, other):
    if other:
        room.other()
        room.host.tick()
    launch = room.launch(tmp_path)
    room.host_does, room.slept = 'publish', 0
    quarantined(launch, 'the host holds no watch yet')
    assert 0 < room.slept <= MAX_AGE / hb.ANSWER_POLL_S


def test_a_host_that_writes_nothing_more_is_waited_for_a_bounded_time(room, tmp_path):
    launch = room.launch(tmp_path)
    room.host_does, room.slept = None, 0
    ops, reason = end(launch)
    assert ops[-1] == 'quarantine'
    # the bound and the staleness bound are both MAX_AGE: either may be met first
    assert 'the host holds no watch yet' in reason or 'the host status is stale' in reason
    assert 0 < room.slept <= MAX_AGE / hb.ANSWER_POLL_S


def test_a_host_that_refuses_the_launch_quarantines_with_its_reason(
        room, tmp_path, monkeypatch):
    launch = room.launch(tmp_path)
    monkeypatch.setattr(room.host, 'journals', lambda: {})
    quarantined(launch, 'the host refused %s: the journal holds no open' % JOURNAL)


def test_a_stale_host_quarantines_without_a_wait(room, tmp_path):
    launch = room.launch(tmp_path)
    room.now += MAX_AGE + 1
    room.slept = 0
    quarantined(launch, 'the host status is stale')
    assert room.slept == 0


def test_a_fired_host_quarantines_without_a_wait(room, tmp_path):
    launch = room.launch(tmp_path)
    room.host.channel.write_status(dict(room.host.report(), state=wd.FIRED, reason='core_silent'))
    room.slept = 0
    quarantined(launch, 'the watchdog is FIRED: core_silent')
    assert room.slept == 0


def test_a_core_that_stops_ends_the_wait(tmp_path, monkeypatch):
    room = Room(tmp_path, monkeypatch, stopping=lambda: True)
    launch = room.launch(tmp_path)
    room.slept = 0
    quarantined(launch, 'the host holds no watch yet')
    assert room.slept == 0


# ── the confined check and the boot sweep ──

def test_a_confined_check_due_before_the_sweep_waits_for_it_and_runs_right_after(
        core, monkeypatch, toolchain):
    mid, _t, _e = _imported(core, monkeypatch, toolchain)
    fake = _Confined({})
    node = _node(core, monkeypatch, fake={'run_confined_check': fake})
    monkeypatch.setattr(isolation.Isolation, 'run_confined', None)   # nothing may reach it
    booted = []
    core._verify.booted = lambda: bool(booted)
    said = []
    monkeypatch.setattr(worker.log, 'info', lambda text, *a: said.append(text))
    for _ in range(3):
        assert core._verify.pass_once()['changed'] is False
    assert fake.seen == [] and node.calls == [] and _vs(core, mid, 'task') == []
    assert sum('wait for the boot sweep' in t for t in said) == 1
    booted.append(True)
    assert core._verify.pass_once()['changed'] is True
    assert len(fake.seen) == 1 and _row(core, mid).errors == 0


def test_a_confined_retry_waits_for_the_sweep_without_spending_an_attempt(
        core, monkeypatch, toolchain):
    mid, _t, _e = _imported(core, monkeypatch, toolchain)
    fake = _Confined({'exit_code': None, 'error': 'timed out after 1s'}, {})
    _node(core, monkeypatch, fake={'run_confined_check': fake})
    assert core._verify.pass_once()['changed'] is True
    core._verify.booted = lambda: False
    assert core._verify.pass_once()['changed'] is False
    assert len(fake.seen) == 1 and (_row(core, mid).state, _row(core, mid).errors) == ('ERROR', 1)


def test_with_the_room_off_a_check_never_asks_about_the_sweep(core, monkeypatch, toolchain):
    mid, _t, _e = _imported(core, monkeypatch, toolchain, enabled=False)
    asked = []
    core._verify.booted = lambda: asked.append(1) or False
    pump(core, lambda: _vs(core, mid, 'task'))
    assert asked == []


def test_the_core_gives_the_verify_worker_the_managers_boot(candidate, quiet_core):
    core = candidate.activate()
    core.start()
    try:
        assert core.verify.world.booted() is False
        core.manager.booted = True
        assert core.verify.world.booted() is True
        woken = []
        core.verify.wake = lambda: woken.append(1)
        core.loop.on_booted()
        assert woken == [1]
    finally:
        core.stop()


def test_the_end_of_the_boot_sweep_wakes_the_verify_worker():
    order = []
    engine = SimpleNamespace(reconcile_orphans=lambda: order.append('sweep') or [])
    loop = runtime.EngineLoop(engine, None, on_booted=lambda: order.append('booted'))
    loop.stop = loop._stop.set      # the real stop wakes a database this loop has none of
    loop.stop()
    loop._run()
    assert order == ['sweep', 'booted']


# ── a status file caught while it is being replaced ──

def refuse_reads(monkeypatch, channel_root, which):
    """The opens of the status file whose number is in *which* are refused, as Windows
    refuses one made during `os.replace`. Returns the numbers opened so far."""
    opened = []

    def guarded(path, *args, **kwargs):
        if str(path) == str(channel_root / 'status.json'):
            opened.append(len(opened) + 1)
            if opened[-1] in which:
                raise PermissionError(13, 'being replaced')
        return open(path, *args, **kwargs)
    monkeypatch.setattr(hb, 'open', guarded, raising=False)
    return opened


@pytest.mark.parametrize('which', [{1}, {1, 2}, {2}, {2, 3}, {3}, {3, 4}])
def test_a_status_read_refused_for_an_instant_still_ends_clean(room, tmp_path, monkeypatch,
                                                              which):
    launch = room.launch(tmp_path)
    opened = refuse_reads(monkeypatch, tmp_path / 'chan', which)
    ops, _ = end(launch)
    assert ops[-1] == 'completion' and max(which) <= len(opened)


def test_a_status_refused_past_the_bound_quarantines_as_unreadable(room, tmp_path, monkeypatch):
    launch = room.launch(tmp_path)
    opened = refuse_reads(monkeypatch, tmp_path / 'chan', range(1, 1000))
    room.slept = 0
    quarantined(launch, 'the host status is unreadable')
    # two looks, the wait's and the report's, each tried a bounded number of times
    assert len(opened) == 2 * hb.STATUS_READS and room.slept == len(opened) - 2
    assert (hb.STATUS_READS - 1) * hb.STATUS_RETRY_S < MAX_AGE


@pytest.mark.parametrize('content', [None, '{', '[]'])
def test_a_status_that_is_missing_or_wrong_is_none_at_once(room, tmp_path, content):
    status = tmp_path / 'chan' / 'status.json'
    status.unlink() if content is None else status.write_text(content, encoding='utf-8')
    room.slept = 0
    assert room.proxy.channel.read_status() is None and room.slept == 0
