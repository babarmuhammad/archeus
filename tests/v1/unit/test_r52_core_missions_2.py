"""R52 probes for archeus/core/sessions/render.py (the cap at its boundary and its tail
form, the one-line flattening of a title, a brief with nothing changed and no package)
and archeus/core/sessions/service.py (the epoch of a session's start). Pure calls only:
the writer, the harness adapters and the node are not reached.
"""

import pytest

from archeus.core.sessions import render, service


def test_a_text_exactly_at_the_cap_is_returned_whole_and_one_more_character_is_noted():
    exact = 'a' * render.CHECKPOINT_CAP
    assert render._cap(exact, render.CHECKPOINT_CAP) == exact
    over = render._cap(exact + 'b', render.CHECKPOINT_CAP)
    assert over.startswith(exact) and over.endswith('[... 1 characters omitted ...]\n\n')


def test_a_tail_cap_keeps_the_last_characters_and_notes_what_it_dropped_before_them():
    text = 'head' + 'x' * 10 + 'tail'
    out = render._cap(text, 4, keep='tail')
    assert out.endswith('tail')
    assert out.startswith('\n\n[... 14 characters omitted ...]\n\n')


@pytest.mark.parametrize('raw,want', [
    ('  one two\tthree four  ', 'one two three four'),
    ('line\nbreak', 'line break'),
    ('　wide　space　', 'wide space'),
    ('', ''),
], ids=['nbsp-tab-line-separator', 'newline', 'ideographic-space', 'empty'])
def test_a_title_is_flattened_to_one_line_of_single_spaces(raw, want):
    assert render._line(raw) == want


def test_a_brief_with_nothing_changed_and_no_package_says_so_and_names_no_package():
    b = {'session': {'id': 'ses_1', 'harness_id': 'pi', 'model': None, 'last_seen_seq': 4},
         'mission': None, 'changes': {'groups': [], 'count': 0},
         'open_problems': [], 'missing': [],
         'context': {'package_id': None, 'as_of_seq': None, 'rebuilt': False},
         'as_of_seq': 4}
    text = render.brief(b)
    assert '## What changed\n\n- nothing\n' in text
    assert 'This session continues no mission.' in text
    assert 'context package' not in text
    assert 'Rendered by Archeus at event 4 from current state.' in text


def test_a_checkpoint_with_no_objective_or_next_action_says_none_and_continues_from_the_diff():
    cp = type('CP', (), {})()
    cp.id, cp.task_id, cp.mission_id, cp.plan_version = 'cp_1', 'tsk_1', 'msn_1', 1
    cp.execution_id, cp.trigger, cp.objective, cp.next_action = 'exe_1', 'stop', '', None
    cp.constraints, cp.success_criteria, cp.completed_steps = [], [], []
    cp.files_changed, cp.decisions, cp.open_problems = [], [], []
    cp.verification, cp.as_of_seq = [], 9
    text = render.checkpoint(cp)
    assert '## Objective\n\n(none)\n' in text
    assert 'continue the task from the diff and the open problems' in text
    assert 'at event 9' in text


@pytest.mark.parametrize('iso,want', [
    ('2026-11-17T10:00:00Z', 1_794_909_600.0),
    ('', 0.0),
    (None, 0.0),
    ('2026-11-17 10:00:00', 0.0),
], ids=['utc-form', 'empty', 'none', 'no-zone-letter'])
def test_a_session_start_in_the_store_form_is_its_utc_epoch_and_anything_else_is_zero(iso, want):
    assert service._epoch(iso) == want
