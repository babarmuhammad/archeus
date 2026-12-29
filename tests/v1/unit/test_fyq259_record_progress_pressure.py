"""record_progress refuses a pressure that is not a finite real number with a ValueError
(the 400 the route maps), the same rule entities.Execution._check applies on write."""
from types import SimpleNamespace

import pytest

from archeus.core.application import executions as X


def _run(monkeypatch, pressure):
    stored = []
    monkeypatch.setattr(X.lifecycle, 'load', lambda tx, cls, id_: SimpleNamespace(
        entity=SimpleNamespace(id='ex-1', state='RUNNING', stream_offset=0, usage=None,
                               pressure=None, context=None, served_level=None,
                               served_model=None)))
    monkeypatch.setattr(X, '_event', lambda *a, **k: None)
    tx = SimpleNamespace(update=lambda cls, id_, got, actor=None: stored.append(got))
    X.record_progress(tx, actor=None, execution_id='ex-1', offset=1, pressure=pressure)
    return stored


@pytest.mark.parametrize('pressure', [
    10 ** 400,            # int past float range: float() raises OverflowError
    '0.5',                # a numeric string float() would accept
    [0.5],
    {'p': 0.5},
    True,
    float('nan'),
])
def test_a_non_finite_or_non_number_pressure_is_a_value_error(monkeypatch, pressure):
    with pytest.raises(ValueError):
        _run(monkeypatch, pressure)


def test_a_finite_number_pressure_is_stored_rounded(monkeypatch):
    got, = _run(monkeypatch, 0.123456789)
    assert got['pressure'] == 0.1235
