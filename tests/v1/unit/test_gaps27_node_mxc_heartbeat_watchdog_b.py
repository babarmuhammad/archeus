"""PV-20 T-2175 (gaps27 b): probes of the MXC heartbeat proxy, the watchdog host's stand-down
path and the confined verifier child. Fakes and injected clocks only: no process starts,
nothing sleeps, the channel is files in tmp_path.

Probes, each with the source line it exercises:
- test_a_refused_launch_does_not_make_a_later_clean_end_unreportable  (xfail) mxc_heartbeat.py:163-166
- test_a_stale_host_is_never_stood_down_from  (pin) mxc_heartbeat.py:142-143, 173-179
- test_a_nonzero_workload_exit_is_returned_as_is  (pin) mxc_verifier.py:70-78
- test_a_cancel_after_a_clean_exit_keeps_the_exit_and_no_fault  (pin) mxc_verifier.py:60-78
"""

from types import SimpleNamespace

import pytest

from archeus.node import mxc_heartbeat as hb
from archeus.node import mxc_ledger
from archeus.node import mxc_verifier
from archeus.node import mxc_watchdog as wd
from archeus.node import mxc_watchdog_host as host_mod

CORE_PID, CORE_TIME = 900, 9000
PID, CREATION_TIME = 4242, 424200
DEADLINE = 10.0
DIGEST = 'a' * 64


class Clock:
    def __init__(self, now=100.0):
        self.now = now

    def __call__(self):
        return self.now


class World:
    """The process table and the kill and sentinel calls, as the host sees them."""

    def __init__(self):
        self.table = {CORE_PID: CORE_TIME}
        self.events = []

    def identity(self, pid):
        return self.table.get(pid)

    def terminate(self, pid, create_time):
        self.events.append(('terminate', pid, create_time))
        self.table.pop(pid, None)
        return True

    def engage(self):
        self.events.append(('sentinel',))
        return True


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(hb, 'HEARTBEAT_ENABLED', True)
    clock, world = Clock(), World()
    ledger = mxc_ledger.Ledger(tmp_path / 'ledger')
    core_side = hb.Channel(tmp_path / 'chan')
    host_side = hb.Channel(tmp_path / 'chan')
    host = host_mod.WatchdogHost(channel=host_side, clock=clock, deadline_s=DEADLINE,
                                 core=(CORE_PID, CORE_TIME), identity_reader=world.identity,
                                 terminate=world.terminate, engage_sentinel=world.engage,
                                 journals=ledger.journals)
    return SimpleNamespace(clock=clock, world=world, ledger=ledger, host=host,
                           host_channel=host_side, core=core_side,
                           proxy=hb.WatchdogProxy(core_side, clock, max_age_s=5.0))


def own(env, name, pid=PID, create_time=CREATION_TIME):
    env.ledger.append(name, 'intent', requested_policy_digest=DIGEST, planned=[], applied=[],
                      observed={})
    env.ledger.append(name, 'ownership', pid=pid, create_time=create_time,
                      requested_policy_digest=DIGEST, applied=[], observed={}, owned=[])
    env.world.table[pid] = create_time


def job(name):
    return {'execution_id': name, 'pid': PID, 'create_time': CREATION_TIME, 'job_ref': name}


def armed(env, name='e1-p1'):
    env.host.tick()                              # the host publishes its status first
    own(env, name)
    env.proxy.record(job(name))
    assert env.host.tick() == wd.ARMED
    return name


class Launch:
    """The launch `ConfinedChild` asks of: `attach`, `wait`, `cancel`, scripted exit."""

    def __init__(self, result):
        self.result, self.attached, self.cancelled = result, None, None
        self.process, self.stop_reason = self, None

    def attach(self, sink, stdin_reader):
        self.attached = (sink, stdin_reader)

    def cancel(self, *, reason):
        self.cancelled = reason
        return {'reason': reason}

    def wait(self, cancelled=lambda: False):
        return self.result


@pytest.fixture
def files(tmp_path):
    stdin, out = tmp_path / 'stdin', tmp_path / 'out.log'
    stdin.write_bytes(b'')
    out.write_bytes(b'')
    return str(stdin), str(out)


# ── the heartbeat proxy ──

@pytest.mark.xfail(strict=True, reason=(
    'archeus/node/mxc_heartbeat.py:163-166 a launch the host refused stays in the proxy '
    'report for the proxy lifetime, so every later clean end on that Core reads UNCERTAIN'))
def test_a_refused_launch_does_not_make_a_later_clean_end_unreportable(env):
    env.host.tick()
    env.proxy.record(job('nowhere-p1'))          # no journal: the host refuses it
    env.host.tick()
    assert 'nowhere-p1' in env.host.rejected
    own(env, 'e1-p1')
    env.proxy.record(job('e1-p1'))
    assert env.host.tick() == wd.ARMED
    assert env.proxy.report()['state'] == wd.ARMED


def test_a_stale_host_is_never_stood_down_from(env):
    armed(env)
    env.clock.now += 6                           # the proxy's bound is 5.0 seconds
    with pytest.raises(wd.WatchdogUnavailable, match='cannot stand down'):
        env.proxy.stand_down()
    assert [m for m in env.host_channel.read() if m['kind'] == 'stand_down'] == []


# ── the confined verifier child ──

@pytest.mark.parametrize('code', [1, -1073741510, 3221225477])
def test_a_nonzero_workload_exit_is_returned_as_is(files, code):
    child = mxc_verifier.ConfinedChild(Launch(code), 5, *files)
    assert child.wait(5) == code
    assert child.fault is None


def test_a_cancel_after_a_clean_exit_keeps_the_exit_and_no_fault(files):
    child = mxc_verifier.ConfinedChild(Launch(7), 5, *files)
    assert child.wait(5) == 7
    child.cancel('late')
    assert child.wait(0) == 7 and child.fault is None
