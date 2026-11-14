"""T-1624: channel reader and heartbeat sender of archeus/node/mxc_heartbeat.py lines 29-110.

Probes, ranked as on the card. Probe 3 (append NaN/Infinity) is already pinned by
test_gaps2_node_mxc_heartbeat.py::test_a_nonfinite_beat_value_never_reaches_the_channel,
so it gets no new test. Probe 5 and probe 10 overlap with that file as well; they are
kept because the card asks for them and they assert the exact messages and offsets.
Probe 7 is a strict xfail: the reader accepts NaN/Infinity that the writer refuses.
All files live under tmp_path; config.write_atomic is replaced with a fake.
"""

import json
import os

import pytest

from archeus.node import mxc_heartbeat as hb


class Clock:
    def __init__(self, now=100.0):
        self.now = now

    def __call__(self):
        return self.now


def channel_at(tmp_path, name='chan'):
    return hb.Channel(tmp_path / name)


def write_lines(channel, data):
    with open(channel.path, 'ab') as stream:
        stream.write(data)


def beat_line(seq, sent_at):
    return ('{"kind":"beat","seq":%d,"sent_at":%s}\n' % (seq, sent_at)).encode('ascii')


# probe 1: mxc_heartbeat.py:45-59
def test_read_missing_file_by_offset(tmp_path):
    channel = channel_at(tmp_path)
    assert channel.read() == []
    channel.offset = 5
    with pytest.raises(ValueError, match='the channel vanished'):
        channel.read()


# probe 2: mxc_heartbeat.py:38-43
def test_append_shape_and_line_format(tmp_path):
    channel = channel_at(tmp_path)
    for bad in ({'kind': 'nope'}, {'seq': 1, 'sent_at': 1.0},
                {'kind': 'beat', 'seq': 1, 'sent_at': 1.0, 'extra': True},
                {'kind': 'beat', 'seq': 1}):
        with pytest.raises(ValueError, match='malformed channel message'):
            channel.append(bad)
    assert not os.path.exists(channel.path)
    channel.append({'sent_at': 1.5, 'seq': 1, 'kind': 'beat'})
    with open(channel.path, 'rb') as stream:
        assert stream.read() == b'{"kind":"beat","sent_at":1.5,"seq":1}\n'


# probe 4: mxc_heartbeat.py:49-61
def test_partial_last_line_waits(tmp_path):
    channel = channel_at(tmp_path)
    write_lines(channel, beat_line(1, 1.0) + b'{"kind":"beat","seq":2,')
    assert [m['seq'] for m in channel.read()] == [1]
    offset_after_first = channel.offset
    assert offset_after_first == len(beat_line(1, 1.0))
    assert channel.read() == []
    assert channel.offset == offset_after_first
    write_lines(channel, b'"sent_at":2.0}\n')
    assert [m['seq'] for m in channel.read()] == [2]


# probe 5: mxc_heartbeat.py:50-55
def test_shrink_raises_and_keeps_offset(tmp_path):
    channel = channel_at(tmp_path)
    write_lines(channel, beat_line(1, 1.0) + beat_line(2, 2.0))
    channel.read()
    kept = channel.offset
    with open(channel.path, 'wb') as stream:
        stream.write(beat_line(1, 1.0))
    with pytest.raises(ValueError, match='the channel shrank'):
        channel.read()
    assert channel.offset == kept


# probe 6: mxc_heartbeat.py:62-68
@pytest.mark.parametrize('bad', [
    b'[1,2]\n',
    b'{"kind":"nope"}\n',
    b'{"kind":"beat","seq":2}\n',
    b'{"kind":"beat","seq":2,"sent_at":2.0,"extra":1}\n',
], ids=['not-a-dict', 'unknown-kind', 'missing-key', 'extra-key'])
def test_malformed_line_does_not_advance_offset(tmp_path, bad):
    channel = channel_at(tmp_path)
    write_lines(channel, beat_line(1, 1.0) + bad)
    with pytest.raises(ValueError, match='malformed channel message'):
        channel.read()
    assert channel.offset == 0


# probe 7: PREMISE. mxc_heartbeat.py:63 accepts NaN/Infinity that append (line 41) refuses.
@pytest.mark.xfail(strict=True, reason=(
    "mxc_heartbeat.py:63 json.loads accepts NaN/Infinity; the writer refuses them at "
    "mxc_heartbeat.py:41 (allow_nan=False), so the reader contract is broken. Reachable only "
    "from a foreign or damaged channel file. Consumers: mxc_watchdog_host.py:102-103 "
    "(NaN dropped, Infinity queued), mxc_watchdog.py:136 rejects it fail-closed."))
@pytest.mark.parametrize('value', ['NaN', 'Infinity', '-Infinity'])
def test_nonfinite_beat_line_is_refused_on_read(tmp_path, value):
    channel = channel_at(tmp_path)
    write_lines(channel, beat_line(1, value))
    with pytest.raises(ValueError):
        channel.read()


# probe 8: mxc_heartbeat.py:100-107
def test_beat_clamps_backwards_clock(tmp_path, monkeypatch):
    monkeypatch.setattr(hb, 'HEARTBEAT_ENABLED', True)
    channel = channel_at(tmp_path)
    clock = Clock(10.0)
    sender = hb.HeartbeatSender(channel, clock)
    sender.beat()
    clock.now = 8.0
    sender.beat()
    clock.now = 12.0
    sender.beat()
    clock.now = True
    with pytest.raises(ValueError, match='the heartbeat clock is unreadable'):
        sender.beat()
    clock.now = float('nan')
    with pytest.raises(ValueError, match='the heartbeat clock is unreadable'):
        sender.beat()
    beats = channel.read()
    assert [b['seq'] for b in beats] == [1, 2, 3]
    assert [b['sent_at'] for b in beats] == [10.0, 10.0, 12.0]
    assert sender.seq == 3


# probe 9: mxc_heartbeat.py:76-82
def test_read_status_non_dict_and_missing_are_none(tmp_path):
    channel = channel_at(tmp_path)
    assert channel.read_status() is None
    with open(channel.status_path, 'w', encoding='utf-8') as stream:
        stream.write('[1, 2]')
    assert channel.read_status() is None
    with open(channel.status_path, 'wb') as stream:
        stream.write(b'\xff\xfe{')
    assert channel.read_status() is None
    with open(channel.status_path, 'w', encoding='utf-8') as stream:
        stream.write('{"at": 1.0, "state": "IDLE"}')
    assert channel.read_status() == {'at': 1.0, 'state': 'IDLE'}


# probe 10: mxc_heartbeat.py:71-74
def test_write_status_mode_and_failure(tmp_path, monkeypatch):
    channel = channel_at(tmp_path)
    calls = []

    def fake_write_atomic(path, text, mode=None):
        calls.append((path, text, mode))
        return True

    monkeypatch.setattr(hb.config, 'write_atomic', fake_write_atomic)
    channel.write_status({'state': 'IDLE', 'at': 2.0})
    assert calls == [(channel.status_path, '{"at": 2.0, "state": "IDLE"}', 0o600)]

    monkeypatch.setattr(hb.config, 'write_atomic', lambda path, text, mode=None: False)
    with pytest.raises(OSError, match='host status not written'):
        channel.write_status({'state': 'IDLE', 'at': 2.0})
