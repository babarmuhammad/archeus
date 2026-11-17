"""archeus/core/knowledge/passes.py: the checks that refuse a model's parsed knowledge output
before anything is stored (blank names and titles, duplicate entities, text over the body
bound, a supersede with no title). Pure functions over parsed dicts; no model, no store."""

import pytest

from archeus.core.domain import entities
from archeus.core.knowledge import passes


@pytest.mark.xfail(strict=True, reason='passes.py:116-124 _check_text: str(text).encode(utf-8) '
                                       'raises UnicodeEncodeError on a lone surrogate from parsed '
                                       'model output, instead of reporting it as a problem')
def test_a_lone_surrogate_in_a_rationale_is_reported_not_a_crash():
    problems = passes.check_decisions({'decisions': [
        {'statement': 'use it', 'rationale': '\ud800'}]})
    assert any('rationale' in p for p in problems)


def test_a_summary_over_the_body_bound_is_reported_with_its_index():
    big = 'a' * (entities.BODY_MAX_BYTES + 1)
    problems = passes.check_knowledge({'entities': [{'name': 'Core', 'summary': big}]})
    assert problems == ['item 0: summary is over %d bytes' % entities.BODY_MAX_BYTES]


def test_two_names_that_differ_only_in_case_are_listed_twice():
    problems = passes.check_knowledge({'entities': [
        {'name': 'Core Api', 'summary': 'a'}, {'name': 'core api', 'summary': 'b'}]})
    assert any('listed twice' in p for p in problems)


def test_a_name_of_only_invisible_format_characters_is_blank():
    problems = passes.check_knowledge({'entities': [
        {'name': '​‍', 'summary': 'a'}]})
    assert problems == ['entities[0].name is blank']


def test_a_lesson_with_a_blank_title_is_reported_and_one_with_a_title_is_not():
    problems = passes.check_lessons({'lessons': [{'title': '  ', 'text': 'x'},
                                                 {'title': 'Ok', 'text': 'y'}]})
    assert problems == ['lessons[0].title is blank']


def test_a_supersede_needs_a_title_and_a_keep_does_not():
    items = [{'verdict': 'supersede', 'title': '', 'text': 'x'},
             {'verdict': 'keep', 'title': None, 'text': 'y'}]
    assert passes.check_consolidation({'items': items}) == [
        'items[0]: a supersede has no title']


def test_a_multi_line_value_is_one_line_when_it_is_recorded():
    assert passes._one_line('first\nsecond\r\nthird') == 'first second third'
