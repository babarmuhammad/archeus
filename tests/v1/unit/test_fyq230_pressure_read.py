"""Q108 read side (owner answer 108): an execution row stored with a non-finite or boolean
pressure is refused on decode, so a listing skips it and logs its id; the write side refuses
such a value (executions.record_progress). No migration: the stored row is left as it is."""

import dataclasses
import json
import logging

import pytest

from archeus.core.domain import entities, ids
from archeus.infra.db import rows


class _Rec(dict):
    def __init__(self, body, **extra):
        super().__init__(id=body['id'], body=json.dumps(body), version=1, created_at='t',
                         updated_at='t', created_by='p', updated_by='p', **extra)


def _body(**over):
    good = entities.Execution(id=ids.new_id('execution'), task_id=ids.new_id('task'),
                              mission_id=ids.new_id('mission'))
    return dict(dataclasses.asdict(good), **over)


@pytest.mark.parametrize('bad', [float('nan'), float('inf'), True])
def test_a_stored_non_finite_or_boolean_pressure_is_refused_on_decode(bad):
    with pytest.raises(ValueError, match='pressure'):
        rows.decode(entities.Execution, _Rec(_body(pressure=bad)))


@pytest.mark.parametrize('bad', [float('nan'), True])
def test_a_listing_skips_and_logs_such_a_row(monkeypatch, caplog, bad):
    caplog.set_level(logging.WARNING, logger='archeus.core')
    bad_body, good_body = _body(pressure=bad), _body(pressure=0.5)
    monkeypatch.setattr(rows, '_select',
                        lambda conn, cls, eq, after=None: [_Rec(bad_body), _Rec(good_body)])
    got = rows.listed(None, entities.Execution)
    assert [r.entity.id for r in got] == [good_body['id']]
    assert any(bad_body['id'] in r.getMessage() for r in caplog.records)


def test_a_finite_pressure_reads_unchanged():
    got = rows.decode(entities.Execution, _Rec(_body(pressure=0.5)))
    assert got.entity.pressure == 0.5
