"""Q108 read side (owner answer 108): an execution row stored with a non-finite or boolean
pressure before the write refusal loads with the pressure read as unknown and a log line;
the row itself is not refused. from_dict is replaced so no full Execution is built."""

import json
import logging

import pytest

from archeus.core.domain import entities
from archeus.infra.db import rows


class _Rec(dict):
    def __init__(self, body, **extra):
        super().__init__(id='execution_x', body=json.dumps(body), version=1, created_at='t',
                         updated_at='t', created_by='p', updated_by='p', **extra)


@pytest.fixture
def seen(monkeypatch):
    got = {}
    monkeypatch.setattr(entities.Execution, 'from_dict',
                        classmethod(lambda cls, data: got.setdefault('data', data)))
    return got


@pytest.mark.parametrize('bad', [float('nan'), float('inf'), True])
def test_a_stored_non_finite_or_boolean_pressure_reads_as_unknown(seen, bad, caplog):
    caplog.set_level(logging.WARNING, logger='archeus.core')
    rows.decode(entities.Execution, _Rec({'pressure': bad}))
    assert seen['data']['pressure'] is None
    assert any('non-finite pressure' in r.getMessage() for r in caplog.records)


def test_a_finite_pressure_reads_unchanged(seen):
    rows.decode(entities.Execution, _Rec({'pressure': 0.5}))
    assert seen['data']['pressure'] == 0.5
