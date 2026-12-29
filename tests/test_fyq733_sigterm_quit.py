"""fyq719/T-9416 #2: the first SIGTERM must ignore further SIGTERMs before it
raises, so a second one cannot cut the terminal restore short."""

import signal

import pytest

from archeus.cli.tui import app as tui_app


class _FakeSig:
    SIGTERM, SIG_DFL = 15, 'DFL'

    def __init__(self):
        self.handlers = {15: 'previous'}

    def signal(self, num, handler):
        prev = self.handlers.get(num)
        self.handlers[num] = handler
        return prev


def test_the_first_sigterm_ignores_the_next_one_before_it_raises(monkeypatch):
    monkeypatch.setattr(tui_app.sys, 'platform', 'linux')
    fake = _FakeSig()
    with tui_app._sigterm_quits(fake):
        with pytest.raises(SystemExit):
            fake.handlers[15](15, None)
        assert fake.handlers[15] is signal.SIG_IGN
    assert fake.handlers[15] == 'previous'
