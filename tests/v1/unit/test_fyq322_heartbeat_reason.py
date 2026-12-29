"""fyq322: the heartbeat report quotes the host's refusal reason without control characters
(QWEN-REVIEW-T-9013 #8). status.json is written by the host; a reason holding a newline
forged a second line in the report. mxc_resources._text refuses such text; this matches it.
"""

import pytest

from archeus.node import mxc_heartbeat as hb
from archeus.node import mxc_watchdog as wd

PID, CREATE_TIME = 41, 900


class Clock:
    def __init__(self, now=100.0):
        self.now = now

    def __call__(self):
        return self.now


@pytest.fixture
def channel(tmp_path, monkeypatch):
    monkeypatch.setattr(hb, 'HEARTBEAT_ENABLED', True)
    return hb.Channel(tmp_path / 'chan')


def job(name='e1-p1'):
    return {'execution_id': name, 'pid': PID, 'create_time': CREATE_TIME, 'job_ref': 'handle'}


def publish(channel, clock, *, state=wd.ARMED, recorded=(), rejected=None):
    channel.write_status({'at': clock.now, 'state': state, 'recorded': list(recorded),
                          'rejected': {} if rejected is None else rejected})


@pytest.mark.parametrize('reason', [
    pytest.param('no journal\nARMED: e9-p1 is fine', id='newline'),
    pytest.param('no journal\r\nforged', id='crlf'),
    pytest.param('no\x00journal\x7f', id='nul-and-del'),
])
def test_a_refusal_reason_with_a_control_character_is_not_reported_raw(channel, reason):
    clock = Clock()
    publish(channel, clock)
    proxy = hb.WatchdogProxy(channel, clock, max_age_s=5.0)
    assert proxy.record(job('e1-p1')) is True
    publish(channel, clock, recorded=['e1-p1'], rejected={'e1-p1': reason})
    report = proxy.report()
    assert report['state'] == wd.UNCERTAIN
    assert report['reason'].startswith('the host refused e1-p1: no')
    assert not any(ord(ch) < 32 or ord(ch) == 127 for ch in report['reason'])
