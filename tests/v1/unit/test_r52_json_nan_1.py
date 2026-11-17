"""R52 NaN/Infinity sweep of archeus: regression probes for the numeric guards that
the parser's NaN and Infinity tokens reach. json.loads accepts them; the guards
below refuse or drop them, so a limit check never sees NaN.

Pins the guarded sites: pressure.reported refuses non-finite and boolean inputs.
"""

import json
import math

import pytest

from archeus.core.execution import pressure as P
from archeus.harnesses import hook


@pytest.mark.parametrize('raw, want', [
    ('nan', 60.0), ('-1', 60.0), ('abc', 60.0), ('-inf', 60.0),
    ('inf', hook.MAX_WAIT_S), ('1e308', hook.MAX_WAIT_S), ('5', 5.0),
])
def test_a_hook_wait_from_the_environment_is_clamped_or_defaulted(raw, want):
    assert hook.wait_s(raw) == want


def test_json_loads_yields_a_nan_that_a_comparison_would_silently_pass():
    got = json.loads('{"x": NaN}')['x']
    assert math.isnan(got) and not (got > 100)


@pytest.mark.parametrize('bad', [float('nan'), float('inf'), float('-inf'), True])
def test_a_non_finite_or_boolean_pressure_input_is_not_measured(bad):
    _ctx, got = P.reported({'input_tokens': bad}, 100, 'declared', 1, None)
    assert got is None


def test_a_non_finite_pressure_input_is_not_measured_even_with_a_good_figure_beside_it():
    _ctx, got = P.reported({'input_tokens': 10, 'cache_read_input_tokens': float('nan')},
                           100, 'declared', 1, None)
    assert got is None

