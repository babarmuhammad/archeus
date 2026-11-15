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


@pytest.mark.xfail(strict=True, reason=(
    "archeus/core/domain/entities.py:1638-1639 UsageSnapshot.utilisation_pct accepts "
    "float('inf'): the check is isinstance and >= 0, so inf passes, while cost_usd at "
    ":1684-1686 refuses it with math.isfinite; the usage feed (application/resources.py:190) "
    "can carry it from a JSON 1e999"))
def test_a_utilisation_is_a_finite_reading():
    with pytest.raises(ValueError, match='utilisation_pct must be a number'):
        _snapshot(utilisation_pct=math.inf)


@pytest.mark.xfail(strict=True, reason=(
    "archeus/core/domain/entities.py:501-506 check_glob admits NUL and other control "
    "characters in a constraint path (world.py:115 passes the caller's constraint "
    "through it); a path with a NUL or a line break is not a usable repository path"))
@pytest.mark.parametrize('pattern', ['src/\x00x', 'src/\nx', 'src/\x1bx'],
                         ids=['nul', 'newline', 'escape'])
def test_a_constraint_path_carries_no_control_characters(pattern):
    with pytest.raises(ValueError):
        E.check_glob(pattern)


@pytest.mark.xfail(strict=True, reason=(
    "archeus/core/domain/entities.py:513 check_constraint looks up CONSTRAINT_SPECS.get"
    "(c['kind']) before any type check, so a list kind (world.py:115 takes it from the "
    "caller) raises TypeError: unhashable type, not the ValueError refusal the rest of the "
    "function gives"))
def test_a_constraint_kind_that_is_not_a_word_is_refused_as_a_value_error():
    with pytest.raises(ValueError):
        E.check_constraint({'kind': ['forbid_dependency'], 'spec': {}})


@pytest.mark.xfail(strict=True, reason=(
    "archeus/core/domain/entities.py:779 Mission._check iterates `rp.get('directives') or ()` "
    "without a list check, so directives=5 is a TypeError out of the mission resources command "
    "(application/resources.py:153 validates by building the Mission) instead of a "
    "'a directive is' refusal"))
def test_a_directive_list_that_is_not_a_list_is_refused_as_a_value_error():
    with pytest.raises(ValueError, match='a directive is'):
        _mission(resource_preferences={'directives': 5})


@pytest.mark.xfail(strict=True, reason=(
    "archeus/core/domain/entities.py:151-155 Entity.from_dict refuses unknown fields with "
    "ValueError (pinned by test_domain.py) but a missing required field reaches cls(**data) "
    "and raises TypeError from the dataclass constructor, which does not name the field"))
def test_a_row_missing_a_required_field_is_refused_as_a_value_error():
    with pytest.raises(ValueError, match='display_name'):
        E.User.from_dict({'id': ids.new_id('user')})


@pytest.mark.xfail(strict=True, reason=(
    "archeus/core/domain/entities.py:94-95 __post_init__ builds a dict subject with "
    "f.type(**v): an extra key in a rebuilt Feedback.subject is a TypeError from Ref's "
    "constructor, where Ref's own refusal (values.py:12-14) and check_ref (entities.py:591-596) "
    "give ValueError"))
def test_a_feedback_subject_with_an_extra_key_is_refused_as_a_value_error():
    with pytest.raises(ValueError):
        _feedback(subject={'kind': 'task', 'id': ids.new_id('task'), 'extra': 1})


def test_a_feedback_subject_in_its_wire_shape_becomes_a_ref():
    tid = ids.new_id('task')
    assert _feedback(subject={'kind': 'task', 'id': tid}).subject == Ref('task', tid)


@pytest.mark.parametrize('pattern', ['src/**', 'lib/*.py'])
def test_a_clean_relative_constraint_path_is_accepted(pattern):
    E.check_glob(pattern)
