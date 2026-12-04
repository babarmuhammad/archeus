"""fyq691 (T-2509 F3): one failed read is retried per pump, not every due read at once.

With Core down every cached path fails together and comes due together; each
retry blocks on the socket, so retrying all of them in one pump froze the
input thread. Also OWNER pins (strict xfail) for the settle gate (T-2509 F2) and
for a failed read that still shows the last figures (T-2508 F10).
"""
import pytest

from archeus.cli.tui import app as A
from archeus.cli.tui import client as C
from archeus.cli.tui.view import Style


class _Down:
    def __init__(self):
        self.gets = []

    def get(self, path):
        self.gets.append(path)
        raise C.CoreError(0, 'network', {'why': 'TimeoutError'})

    def post(self, path, body):
        return {}


class _Flaky:
    def __init__(self):
        self.down = set()

    def get(self, path):
        if path in self.down:
            raise C.CoreError(503, 'unavailable')
        return {'items': []}, 1

    def post(self, path, body):
        return {}


def _app(core, t):
    app = A.App(core, Style(False, 'dark', False), size=lambda: (100, 30), stream=False,
                clock=lambda: t[0])
    app.signal('stream_open')
    return app


def test_pump_retries_at_most_one_failed_read_per_tick():
    t = [0.0]
    core = _Down()
    app = _app(core, t)
    for p in ('/a', '/b', '/c', '/d'):
        app.read(p)
    t[0] += 3
    core.gets.clear()
    app.pump()
    assert len(core.gets) <= 1


@pytest.mark.xfail(strict=True, reason='OWNER: a read that fails for good holds the reconnect in '
                   'resynced and blocks commands (T-2509 F2); pinned by test_fyq679 until the '
                   'owner sets a retry bound')
def test_a_resync_settles_once_a_permanently_failing_read_is_given_up_on():
    t = [0.0]
    core = _Flaky()
    core.down.add('/bad')
    app = _app(core, t)
    app.read('/bad')
    app.signal('stream_lost')
    app.signal('stream_open')
    assert app.conn['conn'] == 'resynced'
    t[0] += 60
    app.pump()
    assert app.conn['conn'] == 'live'


@pytest.mark.xfail(strict=True, reason='OWNER: app.read keeps the last good body on a failed read, '
                   'so the Now screen shows old figures as current (T-2508 F10)')
def test_a_failed_read_does_not_hand_back_the_last_good_body():
    t = [0.0]
    core = _Flaky()
    app = _app(core, t)
    assert app.read('/m')['data'] == {'items': []}
    core.down.add('/m')
    app.invalidate(lambda p: True)
    t[0] += 60
    assert app.read('/m')['data'] is None
