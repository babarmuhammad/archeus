"""archeus/core/automation/matcher.py: what an automation's template and schedule trigger accept
and how a trigger's periods and tests read an event. Pure functions; no store, no clock."""

import pytest

from archeus.core.automation import matcher as M

TEMPLATE = {'title': 'Sync {payload.name}', 'objective': 'Look at {event.type}'}


@pytest.mark.xfail(strict=True, reason='matcher.py:129 validate_template: `template.get(...) or []` '
                                       'reads an empty text or zero as no criteria, where a '
                                       'non-list is refused (line 130-135)')
@pytest.mark.parametrize('criteria', ['', 0, False], ids=['empty-text', 'zero', 'false'])
def test_a_falsy_success_criteria_that_is_not_a_list_is_refused(criteria):
    with pytest.raises(M.Invalid):
        M.validate_template({**TEMPLATE, 'success_criteria': criteria})


def test_an_absent_or_null_success_criteria_is_no_criteria():
    assert M.validate_template(TEMPLATE)['success_criteria'] == []
    assert M.validate_template({**TEMPLATE, 'success_criteria': None})['success_criteria'] == []


def test_a_template_placeholder_outside_the_allowed_names_is_refused():
    with pytest.raises(M.Invalid, match='not a placeholder'):
        M.validate_template({**TEMPLATE, 'title': 'x {payload}'})


def test_a_schedule_of_zero_minutes_is_refused_and_one_day_is_accepted():
    with pytest.raises(M.Invalid):
        M.validate_trigger({'kind': 'schedule', 'every': '0m'}, {'x'})
    assert M.validate_trigger({'kind': 'schedule', 'every': '1d'}, {'x'}) == {
        'kind': 'schedule', 'every': '1d'}


def test_a_schedule_of_eight_days_is_refused_and_seven_is_the_cap():
    assert M.validate_trigger({'kind': 'schedule', 'every': '7d'}, {'x'})['every'] == '7d'
    with pytest.raises(M.Invalid, match='7 days'):
        M.validate_trigger({'kind': 'schedule', 'every': '8d'}, {'x'})


def test_a_not_glob_test_on_a_key_the_event_lacks_fires():
    trig = M.validate_trigger({'kind': 'event', 'type': 'e', 'where': {'k': {'not_glob': 'x*'}}},
                              {'e'})
    assert M.matches(trig, 'e', {})[0] is True


def test_a_due_time_in_the_future_is_not_fired_early():
    assert M.next_due(100, 60, 50) == 100


def test_missed_periods_fire_once_at_the_next_grid_time():
    assert M.next_due(100, 60, 400) == 460


def test_a_payload_value_is_cut_to_the_limit_and_its_controls_are_spaces():
    out = M.render({'title': 'T {payload.v}', 'objective': 'o'}, 'e', 1, ('task', 't1'),
                   {'v': 'a\x00b' + 'c' * 500})
    assert out['title'].startswith('T a b') and len(out['title']) <= M.MAX_VALUE
