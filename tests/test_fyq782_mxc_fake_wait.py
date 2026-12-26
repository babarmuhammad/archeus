"""fyq782 (T-9353 F1): the shipped FakeMxc process takes the same wait() keyword the real
transport takes, so the pump's cancelled= call reaches the fake without a TypeError."""
from archeus.node import mxc


def test_the_fake_wait_takes_the_cancelled_keyword_the_pump_passes():
    proc = mxc.FakeProcess(mxc.FakeOutcome(launcher_exit=0), pid=7)
    assert proc.wait(None, cancelled=lambda: False) == 0
