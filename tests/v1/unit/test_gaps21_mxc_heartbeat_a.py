"""T-1701: the `mxc_heartbeat` gaps left once test_gaps2_node_mxc_heartbeat.py and
test_gaps19_node_mxc_heartbeat_a.py are in place.

Probes: a failed append keeps the sender's sequence, a boolean clock is refused, and
WatchdogProxy answers unavailable, never armed, for a boolean timestamp, a state word
outside the exact set, a clock that raises, a non-UTF-8 status file and a NaN timestamp.
Files live under tmp_path; no atomic writer, no OS call, no real watchdog.
"""

import json

import pytest

from archeus.node import mxc_heartbeat as hb
from archeus.node import mxc_watchdog as wd

JOB = {'execution_id': 'e1-p1', 'pid': 101, 'create_time': 555, 'job_ref': 'job-1'}


@pytest.fixture
def open_channel(monkeypatch):
    monkeypatch.setattr(hb, 'HEARTBEAT_ENABLED', True)


class Clock:
    def __init__(self, now=100.0):
        self.now = now

    def __call__(self):
        return self.now


class Recorder:
    def __init__(self, fail_first=False):
        self.lines, self.fail_first = [], fail_first

    def append(self, message):
        if self.fail_first:
            self.fail_first = False
            raise OSError('disk full')
        self.lines.append(message)


def status_channel(tmp_path, body):
    channel = hb.Channel(tmp_path / 'chan')
    with open(channel.status_path, 'wb') as stream:
        stream.write(body)
    return channel


def armed_status(**fields):
    status = {'at': 100.0, 'state': wd.ARMED, 'recorded': [], 'rejected': {}}
    status.update(fields)
    return json.dumps(status).encode('utf-8')


# probe 1: mxc_heartbeat.py:104-111 (seq and sent_at move only after append returns)
def test_a_failed_append_keeps_the_sequence_so_no_beat_is_skipped(open_channel):
    recorder = Recorder(fail_first=True)
    sender = hb.HeartbeatSender(recorder, Clock(5.0))
    with pytest.raises(OSError):
        sender.beat()
    assert (sender.seq, sender.sent_at) == (0, None)
    sender.beat()
    assert recorder.lines == [{'kind': 'beat', 'seq': 1, 'sent_at': 5.0}]


# probe 2: mxc_heartbeat.py:106-107 (bool is an int to Python, not a clock reading)
def test_a_boolean_clock_is_refused_before_anything_is_appended(open_channel):
    recorder = Recorder()
    with pytest.raises(ValueError, match='heartbeat clock is unreadable'):
        hb.HeartbeatSender(recorder, lambda: True).beat()
    assert recorder.lines == []


# probe 3: mxc_heartbeat.py:128-132 (a boolean 'at' would pass the window test at now=1.0)
def test_a_host_status_with_a_boolean_timestamp_is_unreadable(open_channel, tmp_path):
    channel = status_channel(tmp_path, armed_status(at=True))
    proxy = hb.WatchdogProxy(channel, Clock(1.0), max_age_s=5.0)
    with pytest.raises(wd.WatchdogUnavailable, match='unreadable'):
        proxy.record(dict(JOB))
    assert proxy.registered == set()
    assert proxy.report()['state'] == wd.UNCERTAIN


# probe 4: mxc_heartbeat.py:130 (states are matched exactly; 'armed' is not ARMED)
def test_a_host_state_in_the_wrong_case_is_unreadable_not_armed(open_channel, tmp_path):
    channel = status_channel(tmp_path, armed_status(state='armed'))
    proxy = hb.WatchdogProxy(channel, Clock(100.0), max_age_s=5.0)
    with pytest.raises(wd.WatchdogUnavailable, match='unreadable'):
        proxy.record(dict(JOB))
    report = proxy.report()
    assert report['state'] == wd.UNCERTAIN and 'unreadable' in report['reason']


# probe 5: mxc_heartbeat.py:134 and :151-154 (report catches only WatchdogUnavailable,
# so a raising clock escapes it; the caller must still never read the host as armed)
def test_a_clock_that_raises_never_reads_the_host_as_armed(open_channel, tmp_path):
    channel = status_channel(tmp_path, armed_status())

    def broken():
        raise RuntimeError('clock gone')

    proxy = hb.WatchdogProxy(channel, broken, max_age_s=5.0)
    try:
        state = proxy.report()['state']
    except RuntimeError:
        return
    assert state != wd.ARMED


# probe 6: mxc_heartbeat.py:80-85 (read_status returns None for bytes the decoder refuses)
def test_a_host_status_that_is_not_utf8_is_unreadable_not_empty(open_channel, tmp_path):
    channel = status_channel(
        tmp_path, b'{"at": 100.0, "state": "ARMED", "recorded": [], "rejected": {}, "reason": "\xff"}')
    assert channel.read_status() is None
    proxy = hb.WatchdogProxy(channel, Clock(100.0), max_age_s=5.0)
    with pytest.raises(wd.WatchdogUnavailable, match='unreadable'):
        proxy.record(dict(JOB))
    assert proxy.report()['state'] == wd.UNCERTAIN


# probe 7: mxc_heartbeat.py:134 (json.load accepts NaN; every comparison with NaN is false)
def test_a_host_status_with_a_nan_timestamp_is_stale_not_fresh(open_channel, tmp_path):
    channel = status_channel(
        tmp_path, b'{"at": NaN, "state": "ARMED", "recorded": [], "rejected": {}}')
    proxy = hb.WatchdogProxy(channel, Clock(100.0), max_age_s=5.0)
    with pytest.raises(wd.WatchdogUnavailable, match='stale'):
        proxy.record(dict(JOB))
    assert proxy.report()['state'] == wd.UNCERTAIN
