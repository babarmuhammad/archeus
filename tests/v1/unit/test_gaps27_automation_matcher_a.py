"""T-1770: matcher.py branches the existing matcher tests do not assert (pure values in and out).

Source lines leaned on, archeus/core/automation/matcher.py:
  24      MAX_VALUE comment: a value substituted from an event is "one line"
  41      _CONTROL = [\x00-\x1f\x7f]+ (U+0085, U+2028, U+2029 are not in the class)
  105-109 next_due: due + every * ((now - due) // every + 1)
  147-157 matches: returns {'type': event_type, 'where': seen}
  160-161 _value: _CONTROL.sub(' ', ...).strip()[:MAX_VALUE]
  164-175 render: sub() substitutes, [:MAX_VALUE] caps the title, criteria copied
"""

import pytest

from archeus.core.automation import matcher as M
from archeus.core.domain import events

TYPES = set(events.REGISTRY)
MODEL_ADDED = 'repository.model_added'


def _template(**kw):
    return M.validate_template({'title': 'T', 'objective': 'O', **kw})


def _sub(value):
    t = M.validate_template({'title': '{payload.x}', 'objective': 'o'})
    return M.render(t, MODEL_ADDED, 1, ('k', 'i'), {'x': value})['title']


def test_next_due_on_an_exact_grid_point_is_the_point_after_it():
    # matcher.py:109: the `+ 1` makes a time equal to now strictly later, not now itself.
    assert M.next_due(1000, 60, 1120) == 1180
    assert M.next_due(1000, 60, 1180) == 1240


def test_next_due_just_under_a_grid_point_lands_on_that_point():
    # matcher.py:109: floor division puts 1179.9 in the period that ends at 1180.
    assert M.next_due(1000, 60, 1179.9) == 1180


def test_render_hands_out_copies_of_the_stored_criteria():
    # matcher.py:175: render copies each criterion, so a mission cannot rewrite its template.
    t = _template(success_criteria=[{'text': 'c', 'check': 'human'}])
    out = M.render(t, MODEL_ADDED, 1, ('k', 'i'), {})
    out['success_criteria'][0]['text'] = 'mutated'
    out['success_criteria'].append({'text': 'extra', 'check': 'automatic'})
    assert t['success_criteria'] == [{'text': 'c', 'check': 'human'}]


def test_render_of_a_template_without_criteria_has_an_empty_list():
    # matcher.py:175: `template.get('success_criteria') or ()` for a dict built without the key.
    assert M.render({'title': 'T', 'objective': 'O'}, MODEL_ADDED, 1, ('k', 'i'),
                    {})['success_criteria'] == []


def test_literal_title_text_counts_toward_the_title_cap():
    # matcher.py:167: the cut applies to the whole rendered title, literal text included.
    t = M.validate_template({'title': 'x' * 199 + '{payload.a}', 'objective': 'o'})
    title = M.render(t, MODEL_ADDED, 1, ('k', 'i'), {'a': 'yy'})['title']
    assert title == 'x' * 199 + 'y'


def test_the_rationale_of_a_trigger_with_no_where_names_nothing():
    # matcher.py:147-157: no where tests means fired on any payload, with an empty rationale.
    t = M.validate_trigger({'type': MODEL_ADDED}, TYPES)
    assert M.matches(t, MODEL_ADDED, {'anything': 1}) == (
        True, {'type': MODEL_ADDED, 'where': {}})


@pytest.mark.xfail(strict=True, reason='defect: matcher.py:41 _CONTROL does not cover '
                   'U+0085, U+2028, U+2029, so a substituted value renders as two lines '
                   '(premise matcher.py:24, _value at matcher.py:161)')
@pytest.mark.parametrize('value', ['a\x85b', 'a b', 'a b'],
                         ids=['nel', 'line-sep', 'para-sep'])
def test_a_substituted_value_is_one_line_under_unicode_line_breaks(value):
    assert _sub(value) == 'a b'
