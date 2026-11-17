"""R52 probes for archeus/core/automation (matcher.py, time math), archeus/core/sessions
(continuity.py, task-key order) and archeus/core/brain/intent.py (what a model's reading
may say as a title or an objective): the schedule period grammar and its bounds, the
due grid when the clock is exactly on it, the numeric order of task keys across
Unicode digits and non-numeric keys, and blank wording in a model's title. The brain
probe is a strict xfail until its blank test accepts the same filler characters the
user-turn checks already refuse (fixed in the next commit).
"""

import pytest

from archeus.core.automation import matcher
from archeus.core.brain import intent as brain
from archeus.core.sessions import continuity

TYPES = {'message.created', 'mission.state_changed'}


@pytest.mark.parametrize('every,seconds', [('1m', 60), ('60', 3600), ('7d', 7 * 86400),
                                           ('  15m  ', 900), ('015m', 900)],
                         ids=['minute', 'bare-is-minutes', 'week-edge', 'padded', 'leading-zero'])
def test_a_schedule_period_takes_its_grammar_and_is_stored_in_normal_form(every, seconds):
    trig = matcher.validate_trigger({'kind': 'schedule', 'every': every}, TYPES)
    assert matcher.every_s(trig) == seconds


@pytest.mark.parametrize('every', ['0m', '59s', '8d', '1000000m', '1h30m', '', '1 w', 5],
                         ids=['zero', 'under-a-minute', 'over-a-week', 'six-digit-overflow',
                              'compound', 'empty', 'unit', 'not-text'])
def test_a_schedule_period_outside_the_grammar_or_its_bounds_is_refused(every):
    with pytest.raises(matcher.Invalid):
        matcher.validate_trigger({'kind': 'schedule', 'every': every}, TYPES)


def test_the_next_schedule_time_is_strictly_after_now_even_exactly_on_the_grid():
    due, every = 1_800_000_000, 900
    assert matcher.next_due(due, every, due) == due + every
    assert matcher.next_due(due, every, due + 2 * every) == due + 3 * every
    assert matcher.next_due(due, every, due - 1) == due


def test_a_missed_schedule_fires_once_at_the_next_grid_point_after_a_long_outage():
    due, every = 1_800_000_000, 3600
    assert matcher.next_due(due, every, due + 10 * 86400 + 1) == due + 241 * every


def test_task_keys_sort_by_their_number_and_the_non_numeric_ones_last():
    keys = ['t10', 'tx', 't2', 't1', 't', 't02']
    assert sorted(keys, key=continuity._plan_order) == ['t1', 't02', 't2', 't10', 't', 'tx']


def test_a_task_key_numbered_with_another_scripts_digits_still_orders_by_value():
    assert sorted(['t٣', 't2'], key=continuity._plan_order) == ['t2', 't٣']


@pytest.mark.parametrize('v', ['ㅤ', '⠀', 'ﾠ', 'ᅟᅠ', 'ㅤ ㅤ'],
                         ids=['hangul-filler', 'braille-blank', 'halfwidth-filler',
                              'choseong-jungseong', 'two-fillers'])
def test_a_title_or_objective_of_blank_fillers_is_refused_like_a_blank_one(v):
    got = brain.check(_ok(title=v, objective=v), FACTS)
    assert sorted(got) == ['new_work has a title', 'new_work states its objective'], (v, got)


FACTS = {'p1': {'kind': 'project', 'id': 'prj_1'}}


def _ok(**kw):
    d = {'kind': 'new_work', 'title': 'Add a flag', 'objective': 'a --flag', 'target': None,
         'project': 'p1', 'mentions': [], 'requirements': [], 'constraints': [],
         'ambiguities': [], 'conflicts': [], 'feedback': None, 'answer': None,
         'confidence': None}
    d.update(kw)
    return d


def test_a_task_key_of_thousands_of_digits_is_ordered_without_converting_it(monkeypatch):
    def refuse(*_a, **_k):
        raise AssertionError('int() on a task key')
    monkeypatch.setattr(continuity, 'int', refuse, raising=False)
    long = 't' + '9' * 5000
    assert sorted([long, 't' + '9' * 4999, 't10'], key=continuity._plan_order) == \
        ['t10', 't' + '9' * 4999, long]


def test_a_task_key_numbered_with_leading_zeros_orders_by_value_then_text():
    assert sorted(['t7', 't007', 't10', 't0'], key=continuity._plan_order) == \
        ['t0', 't007', 't7', 't10']
