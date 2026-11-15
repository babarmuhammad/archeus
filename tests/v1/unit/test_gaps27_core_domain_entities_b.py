"""Gap probe for archeus/core/domain/entities.py, reached from API and event-log input.

Only shapes that user input, a usage feed or an event-log row can carry are probed.
Values the program builds itself are caller-bug-only and are not probed here. Each
strict xfail is a defect the existing entity probes (test_gaps_core_domain_entities_a/_b,
test_domain) do not pin.
"""

import math

import pytest

from archeus.core.domain import entities as E, ids
from archeus.core.domain.values import Ref

WS = ids.GLOBAL_WORKSPACE


def _snapshot(**kw):
    base = dict(id=ids.new_id('usage_snapshot'), account_id=ids.new_id('account'), window='5h',
                utilisation_pct=42.5, source='usage_api', observed_at='2026-11-15T00:00:00Z')
    base.update(kw)
    return E.UsageSnapshot(**base)


def _mission(**kw):
    return E.Mission(id=ids.new_id('mission'), workspace_id=WS, title='T', objective='O', **kw)


def _feedback(**kw):
    base = dict(id=ids.new_id('feedback'), subject=Ref('task', ids.new_id('task')),
                signal='positive')
    base.update(kw)
    return E.Feedback(**base)


def test_a_utilisation_is_a_finite_reading():
    with pytest.raises(ValueError, match='utilisation_pct must be a number'):
        _snapshot(utilisation_pct=math.inf)


@pytest.mark.parametrize('pattern', ['src/\x00x', 'src/\nx', 'src/\x1bx'],
                         ids=['nul', 'newline', 'escape'])
def test_a_constraint_path_carries_no_control_characters(pattern):
    with pytest.raises(ValueError):
        E.check_glob(pattern)


def test_a_constraint_kind_that_is_not_a_word_is_refused_as_a_value_error():
    with pytest.raises(ValueError):
        E.check_constraint({'kind': ['forbid_dependency'], 'spec': {}})


def test_a_directive_list_that_is_not_a_list_is_refused_as_a_value_error():
    with pytest.raises(ValueError, match='a directive is'):
        _mission(resource_preferences={'directives': 5})


def test_a_row_missing_a_required_field_is_refused_as_a_value_error():
    with pytest.raises(ValueError, match='display_name'):
        E.User.from_dict({'id': ids.new_id('user')})


def test_a_feedback_subject_with_an_extra_key_is_refused_as_a_value_error():
    with pytest.raises(ValueError):
        _feedback(subject={'kind': 'task', 'id': ids.new_id('task'), 'extra': 1})


def test_a_feedback_subject_in_its_wire_shape_becomes_a_ref():
    tid = ids.new_id('task')
    assert _feedback(subject={'kind': 'task', 'id': tid}).subject == Ref('task', tid)


def test_a_reference_wire_with_an_extra_key_is_refused_as_a_value_error():
    with pytest.raises(ValueError):
        Ref.from_wire({'kind': 'task', 'id': ids.new_id('task'), 'extra': 1})


@pytest.mark.parametrize('pattern', ['src/**', 'lib/*.py'])
def test_a_clean_relative_constraint_path_is_accepted(pattern):
    E.check_glob(pattern)
