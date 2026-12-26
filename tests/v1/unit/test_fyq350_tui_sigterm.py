import signal
import sys

import pytest

from archeus.cli.tui import app as A
from claude_sessions import render, term


class FakeApp:
    quit = False
    stream = None
    conn = {'conn': 'live'}
    dirty = False

    def size(self):
        return (80, 24)

    def pump(self):
        return False

    def frame(self):
        return []


@pytest.mark.skipif(sys.platform == 'win32', reason='SIGTERM guard is POSIX only')
def test_sigterm_guard_is_armed_before_the_screen_opens(monkeypatch):
    seen = {}

    def fake_init():
        seen['handler'] = signal.getsignal(signal.SIGTERM)

    monkeypatch.setattr(render, 'screen_init', fake_init)
    monkeypatch.setattr(render, 'screen_restore', lambda: None)
    monkeypatch.setattr(term, 'restore', lambda: None)
    A.run(FakeApp(), live=True, once=True)
    assert seen['handler'] is not signal.SIG_DFL
