"""R52 probe of the pressure value that record_progress stores (executions.py:425):
pressure.reported divides used tokens by the window. A finite but tiny window makes
that ratio overflow to inf, and inf would be stored and would hand the execution off
at once. NaN and inf inputs and bool figures are already refused upstream of the
division, so only the ratio is probed.
"""

import math

import pytest

from archeus.core.execution import pressure as P


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='archeus/core/execution/pressure.py:37-38 used / float(window) overflows to inf '
                          'for a finite but tiny window, and the inf is returned as the pressure')
def test_a_tiny_window_never_yields_an_infinite_pressure():
    _ctx, got = P.reported({'input_tokens': 10}, 5e-324, 'declared', 1, None)
    assert got is None or math.isfinite(got)


def test_an_ordinary_window_gives_a_finite_pressure():
    _ctx, got = P.reported({'input_tokens': 50}, 100, 'declared', 1, None)
    assert got == 0.5
