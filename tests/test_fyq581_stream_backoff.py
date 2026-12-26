import queue

import pytest

from archeus.cli.tui import client as C


class _Halt:
    """Stops the stream thread after three reconnect waits and records each wait."""

    def __init__(self):
        self.waits = []

    def is_set(self):
        return len(self.waits) >= 3

    def set(self):
        pass

    def wait(self, delay):
        self.waits.append(delay)


class _Core:
    def __init__(self, frames):
        self.frames = frames

    def rediscover(self):
        pass

    def get(self, path):
        return {}, 7

    def events(self, last_id=None):
        yield {'event': C.OPENED}
        yield from self.frames


@pytest.mark.parametrize('frames', [[], [{'event': 'heartbeat'}]], ids=['empty', 'heartbeat'])
def test_a_stream_that_opens_and_delivers_no_frame_backs_off_each_time(frames):
    s = C.Stream(_Core(frames), queue.Queue())
    s._halt = _Halt()
    s.run()
    assert s._halt.waits == [0.25, 0.5, 1.0]
