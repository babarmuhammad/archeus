import pytest

from claude_sessions.plan_execute import edit_plan

PLAN = '# Plan\n\n1. A\n   a1\n\n   a2\n2. B\n- b1\n\n## Later\n3. C\n```\n# not a heading\n```\n\nNotes for all.'


def test_a_deleted_step_takes_its_own_lines_with_it():
    assert edit_plan(PLAN, 'delete', 0) == (
        '# Plan\n\n1. B\n- b1\n\n## Later\n2. C\n```\n# not a heading\n```\n\nNotes for all.')


def test_a_heading_between_two_steps_stays_when_the_step_goes():
    assert edit_plan(PLAN, 'delete', 1) == (
        '# Plan\n\n1. A\n   a1\n\n   a2\n\n## Later\n2. C\n```\n# not a heading\n```\n\nNotes for all.')


def test_what_follows_the_last_step_stays_when_it_goes():
    assert edit_plan(PLAN, 'delete', 2) == '# Plan\n\n1. A\n   a1\n\n   a2\n2. B\n- b1\n\n## Later\n\nNotes for all.'


@pytest.mark.parametrize('index, to, want', [
    (0, '1', '1. B\n   b\n2. A\n   a\n3. C\n   c'),
    (0, '2', '1. B\n   b\n2. C\n   c\n3. A\n   a'),
    (2, '0', '1. C\n   c\n2. A\n   a\n3. B\n   b'),
])
def test_a_moved_step_keeps_its_own_lines(index, to, want):
    assert edit_plan('1. A\n   a\n2. B\n   b\n3. C\n   c', 'move', index, to) == want


def test_a_step_added_at_the_end_goes_before_the_closing_notes():
    assert edit_plan('1. A\n   a\n\nNotes.', 'insert', 1, 'B') == '1. A\n   a\n2. B\n\nNotes.'
