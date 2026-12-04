"""fyq679: a failed read in the TUI is asked again, and a reconnect settles only
once the visible reads have actually been answered (p17-design-gate §7)."""

from archeus.cli._api import endpoints
from archeus.cli.tui import app as A, client as C
from archeus.cli.tui.view import Style

SYNC = endpoints.sync()
ATTN = endpoints.attention_items()


class Core:
    def __init__(self):
        self.down, self.gets = set(), []

    def get(self, path):
        self.gets.append(path)
        if path in self.down:
            raise C.CoreError(503, 'unavailable')
        if path == SYNC:
            return {'client': {'scopes': ['observe', 'control']}}, 1
        return {'items': []}, 1

    def post(self, path, body):
        return {}


def make(core, t):
    app = A.App(core, Style(False, 'dark', False), size=lambda: (100, 30), stream=False,
                clock=lambda: t[0])
    app.signal('stream_open')
    return app


def test_a_read_that_failed_with_503_is_asked_again_once_core_is_back():
    t = [0.0]
    core = Core()
    core.down.add(SYNC)
    app = make(core, t)
    assert app.can('control') is False
    core.down.clear()
    t[0] += 60
    app.pump()
    assert app.can('control') is True, 'the restored endpoint must be read again'


def test_a_resync_does_not_settle_while_a_visible_read_still_fails():
    t = [0.0]
    core = Core()
    core.down.add(ATTN)
    app = make(core, t)
    app.read(ATTN)
    app.signal('stream_lost')
    app.signal('stream_open')
    assert app.conn['conn'] == 'resynced'
    app.read(ATTN)
    t[0] += 60
    app.pump()
    assert app.conn['conn'] == 'resynced', 'settle waits for the visible reads'
    core.down.clear()
    t[0] += 60
    app.pump()
    assert app.conn['conn'] == 'live'
