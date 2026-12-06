"""fyq831: one failing channel message does not drop the messages after it in the batch."""

import pytest

from archeus.node import mxc_watchdog as wd
from archeus.node import mxc_watchdog_host as host_mod


class Channel:
    damaged = 0

    def __init__(self, messages):
        self.messages = messages

    def read(self):
        return self.messages

    def write_status(self, report):
        pass


class Dog:
    state = wd.ARMED
    armed_at = 0.0
    reason = 'armed'

    def report(self):
        return {'recorded': ['e1', 'e2'], 'verdicts': []}

    def stand_down(self, reason):
        self.stood_down = reason


def host(messages):
    return host_mod.WatchdogHost(
        channel=Channel(messages), clock=lambda: 1.0, deadline_s=10.0, core=(900, 9000),
        identity_reader=lambda pid: 9000, terminate=lambda pid, create_time: True,
        engage_sentinel=lambda: True, journals=lambda: {})


def beat(seq):
    return {'kind': 'beat', 'seq': seq, 'sent_at': 2.0}


def test_a_failing_message_keeps_the_beats_after_it():
    h = host([beat(1), {'kind': 'no_such_kind'}, beat(2)])
    h.dog = Dog()
    h._read_channel()
    assert [b['seq'] for b in h.pending] == [1, 2]
    assert h.channel_fault == 'channel message failed: AttributeError'


def test_a_stand_down_naming_one_of_several_recorded_does_not_stop_the_watch():
    dog = Dog()
    h = host([{'kind': 'stand_down', 'execution_id': 'e1', 'reason': 'done'}])
    h.dog = dog
    h._read_channel()
    assert not hasattr(dog, 'stood_down')


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: a stand_down naming one of several recorded executions is dropped without a trace; '
    'recommended: keep watching all of them and put the refused stand_down in the status reason'))
def test_a_refused_stand_down_is_reported():
    h = host([{'kind': 'stand_down', 'execution_id': 'e1', 'reason': 'done'}])
    h.dog = Dog()
    h._read_channel()
    assert 'stand' in h.report()['reason']
