"""Triage fyq1026 (Qwen T-2560 #6): a non-ProbeStepError raised while assigning the child to
the Job still abandons the suspended child, so it is not left outside the Job."""
import pytest

from tools.pv20_appc import nd0_probe as P


class Bind:
    def __init__(self):
        self.abandoned = []

    def assign(self, job, proc):
        raise ValueError('ctypes argtype conversion')

    def resume(self, proc):
        raise AssertionError('resumed after a failed assign')

    def abandon(self, proc):
        self.abandoned.append(proc)


def test_unexpected_error_in_assign_abandons_the_child():
    b = Bind()
    with pytest.raises(ValueError):
        P.start(b, 'job', {'id': 1})
    assert b.abandoned == [{'id': 1}]
