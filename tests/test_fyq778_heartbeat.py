"""fyq778 (Qwen T-9340 #1): an SSE heartbeat is a comment, not a frame. The stream
consumer must not hand it to the invalidation queue nor post a 'frame' signal."""

from archeus.cli.tui import client as C


class _Core:
    """Yields the scripted events, then halts the stream so run() returns."""

    def __init__(self, *frames):
        self.frames, self.stream = list(frames), None

    def rediscover(self):
        pass

    def get(self, path):
        return None, 5

    def events(self, last):
        yield from self.frames
        self.stream.stop()


class _Out:
    def __init__(self):
        self.got = []

    def put(self, item):
        self.got.append(item)


def _run(*frames):
    out, core = _Out(), _Core({'event': C.OPENED}, *frames)
    s = C.Stream(core, out)
    core.stream = s
    s.run()
    return out.got


def test_a_heartbeat_is_not_posted_as_a_frame_or_a_frame_signal():
    assert _run({'event': 'heartbeat'}) == [('signal', 'resync'), ('signal', 'stream_open')]


def test_a_heartbeat_between_real_frames_leaves_them_and_the_cursor_alone():
    real = {'id': 7, 'event': 'x', 'data': {}}
    got = _run(real, {'event': 'heartbeat'})
    assert got == [('signal', 'resync'), ('signal', 'stream_open'), ('frame', real)]
