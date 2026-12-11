"""Glob wildcards `*`, `?` and `[` share one budget of MAX_STARS in validate_trigger."""

import pytest

from archeus.core.automation import matcher as M
from archeus.core.domain import events

TYPES = set(events.REGISTRY)
MODEL_ADDED = 'repository.model_added'          # a registered, non-forbidden type


def _trigger(**where):
    """The stored form of an event trigger, as test_gaps_core_automation_matcher.py
    builds it (:29-30)."""
    return M.validate_trigger({'kind': 'event', 'type': MODEL_ADDED, 'where': where}, TYPES)


def _validate(pattern):
    """validate_trigger over one glob test on field f — the writer-thread seam."""
    return M.validate_trigger(
        {'kind': 'event', 'type': MODEL_ADDED, 'where': {'f': {'glob': pattern}}}, TYPES)



@pytest.mark.parametrize('pattern', ['?' * 9, '?' * 30], ids=['nine', 'thirty'])
def test_a_pattern_of_question_marks_beyond_the_budget_is_refused(pattern):
    assert len(pattern) <= M.MAX_VALUE
    with pytest.raises(M.Invalid):
        _validate(pattern)



@pytest.mark.parametrize('pattern', ['[a-z]' * 9, '[0-9]' * 20], ids=['nine', 'twenty'])
def test_a_pattern_of_character_classes_beyond_the_budget_is_refused(pattern):
    assert len(pattern) <= M.MAX_VALUE
    with pytest.raises(M.Invalid):
        _validate(pattern)



def test_the_budget_is_one_budget_across_the_three_forms():
    nine = 'a*b?' + '[x]' * 7
    eight = 'a*b?' + '[x]' * 6
    assert len(nine) <= M.MAX_VALUE and len(eight) <= M.MAX_VALUE
    with pytest.raises(M.Invalid):
        _validate(nine)
    assert _validate(eight) == {'kind': 'event', 'type': MODEL_ADDED,
                                'where': {'f': {'glob': eight}}}



def test_the_star_budget_is_unchanged():
    assert _validate('*' * 8) == {'kind': 'event', 'type': MODEL_ADDED,
                                  'where': {'f': {'glob': '*' * 8}}}
    with pytest.raises(M.Invalid, match='8 wildcards'):
        _validate('*' * 9)



@pytest.mark.parametrize('pattern', ['[[', 'a[b', 'x]' * 9],
                         ids=['double-open', 'unterminated', 'closing-only'])
def test_a_pattern_that_only_looks_like_a_class_is_counted_once_per_bracket(pattern):
    assert len(pattern) <= M.MAX_VALUE
    assert _validate(pattern) == {'kind': 'event', 'type': MODEL_ADDED,
                                  'where': {'f': {'glob': pattern}}}



@pytest.mark.parametrize('test, value, fired', [
    ({'glob': 'v[0-9]?'}, 'v12', True),         # one class + one `?`: two atoms
    ({'glob': 'v[0-9]?'}, 'vx', False),
    ({'not_glob': '*.log'}, 'app.log', False),  # not_glob semantics untouched
], ids=['class-qmark-hit', 'class-qmark-miss', 'not-glob-hit'])
def test_an_accepted_glob_still_matches_the_way_it_matched_before(test, value, fired):
    t = _trigger(path=test)
    assert M.matches(t, MODEL_ADDED, {'path': value})[0] is fired
