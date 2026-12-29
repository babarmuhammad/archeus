"""archeus/core/knowledge/passes.py `_blank`: a value made only of control characters is
blank, not content. `_blank` filters the Unicode format (`Cf`) family and then calls
`str.strip()`, so the non-whitespace controls (`Cc`: NUL, BEL, ESC, the C1 set) survive
both and count as content. These gates are the only
thing between a model answer and a stored `KnowledgeItem.title`, so a name of `\\x00\\x1b`
must be reported as `entities[0].name is blank`. Pure functions over plain dicts: no store,
no model, no filesystem.

Keepers pin the other side: a name that merely *contains* a control character, and a name
built of the zero-width characters the owner ruled allowed (Q300) around real text, are not
blank -- widening the filter must not turn it into a content policy.
"""

from archeus.core.knowledge import passes


# ---------------------------------------------------------------- probe 1: the helper

def test_a_name_of_only_c0_control_characters_is_blank():
    assert passes._blank('\x00\x1b\x07') is True


def test_a_name_of_only_c0_control_characters_beyond_esc_is_blank():
    assert passes._blank('\x01\x02') is True


def test_a_name_of_only_c1_control_characters_is_blank():
    assert passes._blank('\x9f\x80') is True


# ---- keepers of what the helper already gets right (green before and after the fix)

def test_a_name_of_only_invisible_format_characters_is_still_blank():
    assert passes._blank('\u200b\ufeff\u202e') is True


def test_a_name_of_only_whitespace_and_separators_is_still_blank():
    assert passes._blank('   \t\n\x0b\x1c') is True


# --------------------------------------------- probe 3 keepers: not a content policy

def test_a_name_that_merely_contains_a_control_character_is_not_blank():
    assert passes._blank('Cache\x00 purge') is False


def test_a_name_of_allowed_zero_width_characters_around_text_is_not_blank():
    assert passes._blank('x\u200c\u200e') is False


def test_a_gate_still_reports_no_problem_for_a_name_that_contains_a_control():
    assert passes.check_knowledge({'entities': [{'name': 'Cache\x00 purge',
                                                 'summary': 's'}]}) == []


def test_a_duplicate_name_is_still_listed_twice():
    problems = passes.check_knowledge({'entities': [
        {'name': 'Cache purge', 'summary': 'a'},
        {'name': 'Cache purge', 'summary': 'b'}]})
    assert "entity 'Cache purge' is listed twice" in problems


def test_an_oversize_summary_is_still_reported():
    from archeus.core.domain import entities
    big = 'a' * (entities.BODY_MAX_BYTES + 1)
    problems = passes.check_knowledge({'entities': [{'name': 'Core', 'summary': big}]})
    assert problems == ['item 0: summary is over %d bytes' % entities.BODY_MAX_BYTES]


def test_non_strings_and_ordinary_empties_are_unchanged():
    assert passes._blank(None) is True
    assert passes._blank(3) is True
    assert passes._blank('') is True
    assert passes._blank('  ') is True


# ------------------------------------------------- probe 2: the gates that use the helper

def test_check_knowledge_reports_a_name_of_only_control_characters_as_blank():
    assert passes.check_knowledge({'entities': [{'name': '\x00\x1b', 'summary': 's'}]}) == [
        'entities[0].name is blank']


def test_check_lessons_reports_a_title_of_only_control_characters_as_blank():
    assert passes.check_lessons({'lessons': [{'title': '\x07\x07', 'text': 't'}]}) == [
        'lessons[0].title is blank']


def test_check_decisions_reports_a_statement_of_only_escape_as_blank():
    assert passes.check_decisions({'decisions': [{'statement': '\x1b', 'rationale': ''}]}) == [
        'decisions[0].statement is blank']


def test_check_consolidation_reports_a_supersede_title_of_only_controls():
    assert passes.check_consolidation({'items': [
        {'verdict': 'supersede', 'title': '\x00\x1b', 'text': 'x'}]}) == [
        'items[0]: a supersede has no title']
