"""fyq694 F2: the TUI retry pump reaches every due failed read, not only the first two.

Each pump retries the first due entry in cache order. When the first two keep
failing for longer than REREAD_MS, the third is never reached and reads_pending()
blocks the settle forever.
"""
from archeus.cli.tui import app as A
from archeus.cli.tui import client as C
from archeus.cli.tui.view import Style

PATHS = ('/a', '/b', '/c')


class _Slow:
    def __init__(self, t, cost):
        self.t, self.cost, self.gets = t, cost, []

    def get(self, path):
        self.gets.append(path)
        self.t[0] += self.cost
        raise C.CoreError(0, 'network', {'why': 'TimeoutError'})

    def post(self, path, body):
        return {}


def test_every_due_failed_read_is_retried_when_each_retry_outlasts_the_reread_delay():
    t = [0.0]
    core = _Slow(t, cost=2.5)
    app = A.App(core, Style(False, 'dark', False), size=lambda: (100, 30), stream=False,
                clock=lambda: t[0])
    app.signal('stream_open')
    for p in PATHS:
        app.read(p)
    core.gets.clear()
    for _ in range(400):
        t[0] += 0.05
        app.pump()
    assert all(p in core.gets for p in PATHS), core.gets
