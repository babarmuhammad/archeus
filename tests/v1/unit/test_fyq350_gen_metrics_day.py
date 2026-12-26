import importlib.util
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))


def _load():
    spec = importlib.util.spec_from_file_location(
        'tool_fyq350_gen_metrics', os.path.join(ROOT, 'tools', 'gen_metrics.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_numeric_stamp_is_a_value_error_not_a_type_error():
    with pytest.raises(ValueError):
        _load()._day(123)


def test_iso_stamp_still_reduces_to_the_day():
    assert _load()._day('2026-11-20T10:00:00Z') == '2026-11-20'
