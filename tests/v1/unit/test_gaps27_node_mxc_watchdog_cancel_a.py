"""Edge probes for the MXC execution watchdog, heartbeat channel and cancellation order
(mxc_watchdog.py, mxc_heartbeat.py, mxc_cancel.py) that the existing mxc suites do not
pin: unreadable status files, beats that name an execution, an integer clock beyond
float range, an unknown execution, and bounds and clocks that overflow.

Seven strict xfails mark source defects: a NaN quiescence bound passes the bound check,
integers beyond float range escape as OverflowError from the isfinite and subtraction
sites, and an unhashable heartbeat kind escapes append as TypeError. Premises that the
existing suites pin on purpose (a bound that elapsed quarantines, a second cancel never
upgrades a quarantine) are not xfailed here.

Fake clocks, fake effects and fake identity readers only; files live under tmp_path.
Nothing starts a process, opens a socket or touches a Job.
"""

import json

import pytest

from archeus.node import mxc_cancel as cancel
from archeus.node import mxc_heartbeat as hb
from archeus.node import mxc_watchdog as wd

JOB = {'execution_id': 'e1-p1', 'pid': 101, 'create_time': 555, 'job_ref': 'job-1'}
EXECUTION = 'ghost-1'
HUGE = 10 ** 400


@pytest.fixture(autouse=True)
def heartbeat_open(monkeypatch):
    monkeypatch.setattr(hb, 'HEARTBEAT_ENABLED', True)


class Clock:
    def __init__(self, now=100.0):
        self.now = now

    def __call__(self):
        return self.now


def status_channel(tmp_path, body):
    channel = hb.Channel(tmp_path / 'chan')
    with open(channel.status_path, 'wb') as stream:
        stream.write(body)
    return channel


def armed_status(**fields):
    status = {'at': 100.0, 'state': wd.ARMED, 'recorded': [], 'rejected': {}}
    status.update(fields)
    return json.dumps(status).encode('utf-8')


def make_watchdog(clock):
    kills = []
    dog = wd.Watchdog(clock=clock, deadline_s=30.0, channel=lambda: [],
                      core_alive=lambda: True, identity_reader=lambda pid: 555,
                      kill=lambda ref: kills.append(ref) or True)
    return dog, kills


def cancel_effects(seen):
    return (lambda execution: seen.append(('revoke', execution)),
            lambda execution: seen.append(('end', execution)),
            lambda execution, deadline: True,
            lambda execution: True)


class Ledger:
    def __init__(self):
        self.writes = []

    def __call__(self, execution, verdict, facts):
        if verdict is None:
            return None
        self.writes.append((execution, verdict, facts))
        return verdict


@pytest.mark.parametrize('body', [None, b'', b'{"at": 100.0', b'[]'],
                         ids=['missing', 'empty', 'corrupt', 'non-dict'])
def test_a_host_status_that_is_missing_empty_corrupt_or_not_a_dict_is_unreadable(tmp_path, body):
    channel = hb.Channel(tmp_path / 'chan')
    if body is not None:
        with open(channel.status_path, 'wb') as stream:
            stream.write(body)
    proxy = hb.WatchdogProxy(channel, Clock(100.0), max_age_s=10.0)
    assert proxy.report()['state'] == wd.UNCERTAIN
    with pytest.raises(wd.WatchdogUnavailable):
        proxy.record(JOB)
    assert channel.read() == []


def test_an_empty_channel_file_reads_as_no_messages(tmp_path):
    channel = hb.Channel(tmp_path / 'chan')
    open(channel.path, 'wb').close()
    assert channel.read() == []
    assert channel.offset == 0


def test_a_beat_that_names_an_execution_is_refused_on_append_and_on_read(tmp_path):
    channel = hb.Channel(tmp_path / 'chan')
    with pytest.raises(ValueError):
        channel.append({'kind': 'beat', 'seq': 1, 'sent_at': 100.0, 'execution_id': 'e1-p1'})
    with open(channel.path, 'ab') as stream:
        stream.write(b'{"execution_id":"e1-p1","kind":"beat","seq":1,"sent_at":100.0}\n')
    assert channel.read() == []
    assert channel.damaged == 1


def test_an_integer_clock_beyond_two_to_the_53_is_beaten_exactly(tmp_path):
    channel = hb.Channel(tmp_path / 'chan')
    big = 10 ** 18
    hb.HeartbeatSender(channel, lambda: big).beat()
    assert channel.read() == [{'kind': 'beat', 'seq': 1, 'sent_at': big}]


def test_an_execution_the_ledger_never_saw_runs_the_full_order_under_its_own_id():
    seen, ledger = [], Ledger()
    verdict = cancel.cancel(EXECUTION, *cancel_effects(seen), ledger,
                            clock=lambda: 0.0, wait_s=5.0)
    assert verdict == cancel.DISPOSED_VERIFIED
    assert seen == [('revoke', EXECUTION), ('end', EXECUTION)]
    (execution, recorded, facts), = ledger.writes
    assert (execution, recorded) == (EXECUTION, cancel.DISPOSED_VERIFIED)
    assert facts['prior'] is None
    assert facts['order'] == ['revoke_admission', 'end_job', 'wait_quiescent',
                              'read_back_resources', 'record']


def test_a_nan_quiescence_bound_is_refused_before_any_effect():
    seen = []
    with pytest.raises(ValueError):
        cancel.cancel(EXECUTION, *cancel_effects(seen), Ledger(),
                      clock=lambda: 0.0, wait_s=float('nan'))
    assert seen == []


def test_an_integer_bound_beyond_float_range_is_refused_before_any_effect():
    seen = []
    with pytest.raises(ValueError):
        cancel.cancel(EXECUTION, *cancel_effects(seen), Ledger(),
                      clock=lambda: 0.0, wait_s=HUGE)
    assert seen == []


def test_a_clock_reading_beyond_float_range_is_refused_as_unreadable(tmp_path):
    channel = hb.Channel(tmp_path / 'chan')
    sender = hb.HeartbeatSender(channel, lambda: HUGE)
    with pytest.raises(ValueError):
        sender.beat()
    assert channel.read() == []


def test_an_age_bound_beyond_float_range_is_refused_as_unavailable(tmp_path):
    with pytest.raises(wd.WatchdogUnavailable):
        hb.WatchdogProxy(hb.Channel(tmp_path / 'chan'), Clock(100.0), max_age_s=HUGE)


def test_a_host_status_timestamp_beyond_float_range_reads_as_uncertain(tmp_path):
    channel = status_channel(tmp_path, armed_status(at=HUGE))
    proxy = hb.WatchdogProxy(channel, Clock(100.0), max_age_s=10.0)
    assert proxy.report()['state'] == wd.UNCERTAIN


def test_a_clock_reading_beyond_float_range_gives_a_verdict_and_does_not_raise():
    clock = Clock(100.0)
    dog, _ = make_watchdog(clock)
    clock.now = HUGE
    assert dog.tick() in (wd.UNCERTAIN, wd.FIRED)


def test_an_unhashable_kind_is_refused_as_malformed_on_append(tmp_path):
    channel = hb.Channel(tmp_path / 'chan')
    with pytest.raises(ValueError):
        channel.append({'kind': ['beat'], 'seq': 1, 'sent_at': 1.0})
    assert channel.read() == []
