"""fyq1538 (T-2747 rows 2, 8, 10c): the automation matcher keeps its bounds.

Row 2: only `*` backtracks in fnmatch, so only `*` counts against MAX_STARS.
Row 8: a stored trigger is checked again when it is matched; a bad one never fires.
Row 10c: a NaN or infinite number in trigger.where is refused, naming the field.
"""

import logging
import math
from types import SimpleNamespace

import pytest

from archeus.core.application import automations as A
from archeus.core.automation import matcher as M
from archeus.core.domain import events

TYPES = set(events.REGISTRY)
MODEL_ADDED = 'repository.model_added'          # a registered, non-forbidden type


def _validate_where(where):
    return M.validate_trigger({'kind': 'event', 'type': MODEL_ADDED, 'where': where}, TYPES)


# row 2 ────────────────────────────────────────────────────────────────────────

def test_question_marks_beyond_the_star_budget_are_accepted():
    pattern = '?' * 32
    assert len(pattern) <= M.MAX_VALUE
    assert _validate_where({'f': {'glob': pattern}})['where'] == {'f': {'glob': pattern}}


def test_character_classes_beyond_the_star_budget_are_accepted():
    pattern = '[0-9]' * 20
    assert len(pattern) <= M.MAX_VALUE
    assert _validate_where({'f': {'glob': pattern}})['where'] == {'f': {'glob': pattern}}


def test_nine_stars_are_refused_and_eight_are_accepted():
    with pytest.raises(M.Invalid, match='8 wildcards'):
        _validate_where({'f': {'glob': '*' * 9}})
    _validate_where({'f': {'glob': '*' * 8}})


def test_question_marks_next_to_eight_stars_do_not_count():
    pattern = '*' * 8 + '?' * 20 + '[x]' * 10
    assert len(pattern) <= M.MAX_VALUE
    _validate_where({'f': {'glob': pattern}})


# row 10c ──────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize('value', [math.nan, math.inf, -math.inf], ids=['nan', 'inf', '-inf'])
def test_a_non_finite_where_number_is_refused_naming_the_field(value):
    with pytest.raises(M.Invalid, match=r'trigger\.where\.x'):
        _validate_where({'x': value})


def test_finite_where_numbers_are_accepted():
    assert _validate_where({'x': 1.5, 'y': 0, 'z': None})['where'] == {'x': 1.5, 'y': 0, 'z': None}


# row 8 ────────────────────────────────────────────────────────────────────────

def _candidates(monkeypatch, trigger, payload):
    a = SimpleNamespace(id='automation_fyq1538', armed_seq=0, workspace_id='w',
                        project_id=None, trigger=trigger)
    monkeypatch.setattr(A, 'enabled', lambda conn: [a])
    monkeypatch.setattr(A, 'scope_of', lambda conn, e: ('w', None))
    e = SimpleNamespace(type=MODEL_ADDED, seq=5, payload=payload)
    return A.candidates(None, e)


def test_a_stored_trigger_over_the_star_budget_never_fires(monkeypatch, caplog):
    stored = {'kind': 'event', 'type': MODEL_ADDED, 'where': {'f': {'glob': '*' * 9}}}
    monkeypatch.setattr(A, '_REFUSED_LOGGED', set(), raising=False)
    with caplog.at_level(logging.WARNING, logger='archeus.core'):
        assert _candidates(monkeypatch, stored, {'f': 'abc'}) == []
        assert _candidates(monkeypatch, stored, {'f': 'abc'}) == []
    assert sum('automation_fyq1538' in r.getMessage() for r in caplog.records) == 1


@pytest.mark.parametrize('stored', [
    {'kind': 'event', 'type': 'no.such.type', 'where': {}},
    {'kind': 'event', 'type': MODEL_ADDED, 'where': {'x': {'glob': 'a', 'extra': 1}}},
], ids=['unregistered-type', 'malformed-where'])
def test_any_stored_trigger_that_fails_validation_is_refused_without_raising(monkeypatch, stored):
    assert _candidates(monkeypatch, stored, {'x': 'a'}) == []


def test_a_valid_stored_trigger_still_fires(monkeypatch):
    stored = {'kind': 'event', 'type': MODEL_ADDED, 'where': {'f': {'glob': 'ab*'}}}
    got = _candidates(monkeypatch, stored, {'f': 'abc'})
    assert [a.id for a, _ in got] == ['automation_fyq1538']
