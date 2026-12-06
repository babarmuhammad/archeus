"""A world thread that crashes while Core stops leaves a log line (T-2435 #4)."""
import logging
from types import SimpleNamespace

from archeus.core import runtime


class _World:
    def __init__(self, loop_box):
        self.loop_box = loop_box
        self.on_wake = self.stopping = None

    def sweep(self):
        return []

    def pass_once(self):
        self.loop_box['l']._stop.set()
        raise RuntimeError('teardown raced')

    def pending(self):
        return 0


def test_a_world_crash_while_stopping_is_logged(caplog):
    box = {}
    db = SimpleNamespace(writer=SimpleNamespace(commit_count=0, wait_commit=lambda *a, **k: None))
    loop = runtime.WorldLoop(_World(box), db, poll_s=0.01, name='t-world')
    box['l'] = loop
    with caplog.at_level(logging.ERROR):
        loop._run()
    assert loop.state == 'stopped'
    assert 't-world thread crashed while Core was stopping' in caplog.text
