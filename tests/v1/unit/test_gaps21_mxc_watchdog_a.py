"""T-1689: uncovered branches of `archeus/node/mxc_watchdog.py`: the exact deadline edge (a
silence of exactly deadline_s fires; the next tick below it does not), an identity observation
that is negative or a float equal to the recorded creation time (refused, no kill), a clock that
reads non-finite (UNCERTAIN, no kill), and stand_down / record refused from UNCERTAIN.

Seams: the clock, heartbeat channel, Core liveness, identity reader and kill are in-process fakes.
No process, job object or PID is touched.
"""

import math

import pytest

from archeus.node import mxc_watchdog as wd


class Clock:
    def __init__(self, t=100.0):
        self.t = t

    def __call__(self):
        return self.t


class Killer:
    def __init__(self):
        self.killed = []

    def __call__(self, ref):
        self.killed.append(ref)
        return True


def make(clock, identity, alive=True):
    killer = Killer()
    w = wd.Watchdog(clock=clock, deadline_s=30.0, channel=lambda: [],
                    core_alive=lambda: alive, identity_reader=lambda pid: identity,
                    kill=killer)
    return w, killer


def job():
    return dict(execution_id='e1', pid=41, create_time=900, job_ref='ref1')


def test_silence_of_exactly_the_deadline_fires_and_one_tick_before_it_does_not():
    clock = Clock(100.0)
    w, killer = make(clock, identity=900)
    w.record(job())
    clock.t = 129.999
    assert w.tick() == wd.ARMED
    clock.t = 130.0
    assert w.tick() == wd.FIRED
    assert w.report()['reason'] == 'core_silent'
    assert killer.killed == ['ref1']


@pytest.mark.parametrize('identity', [-1, 900.0])
def test_a_negative_or_float_identity_is_uncertain_and_never_authorises_a_kill(identity):
    clock = Clock(100.0)
    w, killer = make(clock, identity=identity, alive=False)
    w.record(job())
    clock.t = 101.0
    assert w.tick() == wd.UNCERTAIN
    assert w.report()['reason'] == 'malformed identity observation'
    assert killer.killed == []


@pytest.mark.parametrize('now', [math.inf, -math.inf])
def test_a_non_finite_clock_is_uncertain_and_kills_nothing(now):
    clock = Clock(100.0)
    w, killer = make(clock, identity=900, alive=False)
    w.record(job())
    clock.t = now
    assert w.tick() == wd.UNCERTAIN
    assert w.report()['reason'] == 'malformed clock observation'
    assert killer.killed == []


def test_an_uncertain_watchdog_refuses_both_a_stand_down_and_a_new_record():
    clock = Clock(100.0)
    w, killer = make(clock, identity=900)
    clock.t = 'soon'
    assert w.tick() == wd.UNCERTAIN
    with pytest.raises(wd.WatchdogUnavailable, match='cannot stand down from UNCERTAIN'):
        w.stand_down('done')
    with pytest.raises(wd.WatchdogUnavailable, match='cannot record a job from UNCERTAIN'):
        w.record(job())
    assert w.state == wd.UNCERTAIN
    assert w.jobs == [] and killer.killed == []
