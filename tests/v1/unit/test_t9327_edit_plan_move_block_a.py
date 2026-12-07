"""T-3247: claude_sessions/plan_execute.py:175-184 — edit_plan 'move' inserts at
a pre-pop line index, so a downward move lands inside the target step's own note
lines and cuts them off their step.

``edit_plan`` builds ``si`` once with ``_step_lines`` (the positions in
``_plan_lines`` of every line matching ``^\\d+\\.\\s``) and the ``move`` branch
does ``line = lines.pop(si[index])``, then ``new_idx = si[dst]``, then
``lines.insert(new_idx, line)``. ``si`` is never corrected after the pop, so for
a downward move (``dst > index``) ``si[dst]`` is one line too far down in the
shrunken list. With single-line steps ``si`` equals the step positions and the
result is right (pinned by tests/test_plan_execute.py:349 test_edit_plan_move_action);
as soon as the target step owns a note line the insert goes *between* that
step's numbered line and its note, so the note ends up attached to the MOVED
step instead of the step that owns it.

Four probes (shape copied from tests/test_plan_execute.py:349/:358/:382 and
tests/v1/unit/test_gaps27_cs_plan_execute_a.py:119, never imported):

1. test_a_move_down_onto_a_step_that_owns_a_note_keeps_the_note_with_its_step
   — RED before the fix: the target step's note is stolen by the moved step.
2. Green control, flat plan, mirroring the existing accepted pin (:349), so the
   fix cannot silently move the flat-plan semantics.
3. Green control, upward move with notes (upward moves are correct today; pinned
   so the fix is only about the downward case).
4. test_a_move_down_to_the_last_position_keeps_every_owners_note_with_it —
   RED before the fix: the last step's note ends up below the moved step, the
   same stale-index fault seen from the other end.

Known separate defect this card does NOT fix and does NOT assert on: a move
leaves the MOVED step's OWN note lines behind — ``lines.pop(si[index])`` pops
only the numbered line, the note lines under the moved step are never carried
with it. That is why probe 4 asserts only that the steps the moved line was
dropped among (Beta/Gamma) keep their own notes, and says nothing about the
line left behind by the moved step.

Pure string function: no fixture, no monkeypatch, no filesystem, no subprocess.
"""

import re

from claude_sessions import plan_execute

STEP_RE = r'^\d+\.\s'


def _numbered(result):
    """Numbered step lines, in file order (no whole-string comparison)."""
    return [ln for ln in result.split('\n') if re.match(STEP_RE, ln)]


def _line_after(result, step_prefix):
    """The raw line immediately after the numbered line starting with
    step_prefix, or None if it is the last line. Raises if no such step line."""
    lines = result.split('\n')
    for i, ln in enumerate(lines):
        if re.match(STEP_RE, ln) and ln.startswith(step_prefix):
            return lines[i + 1] if i + 1 < len(lines) else None
    raise AssertionError(f'no step line starting with {step_prefix!r} in {lines!r}')


def test_a_move_down_onto_a_step_that_owns_a_note_keeps_the_note_with_its_step():
    """plan_execute.py:175-184: move Alpha down onto Beta, which owns a note.
    The insert must go after Beta's note block, not between '2. Beta' and it."""
    plan = '1. Alpha\n2. Beta\n   beta note\n3. Gamma'
    result = plan_execute.edit_plan(plan, 'move', index=0, text='1')
    assert _numbered(result) == ['1. Beta', '2. Alpha', '3. Gamma']
    assert _line_after(result, '1. Beta') == '   beta note'
    # '2. Alpha' comes after the note, i.e. the note is still inside Beta's block
    lines = result.split('\n')
    assert lines[lines.index('   beta note') + 1] == '2. Alpha'


def test_a_move_down_flat_plan_result_is_unchanged():
    """Green control mirroring tests/test_plan_execute.py:349: with no note
    lines the loop added by the fix runs zero times and the flat result must
    stay byte-identical to the accepted behaviour."""
    result = plan_execute.edit_plan(
        '1. first step\n2. second step\n3. third step', 'move', index=0, text='2')
    assert _numbered(result) == ['1. second step', '2. third step', '3. first step']
    assert len(result.split('\n')) == 3


def test_a_move_up_onto_a_step_that_owns_a_note_keeps_the_note_with_its_step():
    """Green control: upward moves already insert before the target's numbered
    line, so the target's note is never touched."""
    plan = '1. Alpha\n   alpha note\n2. Beta\n3. Gamma'
    result = plan_execute.edit_plan(plan, 'move', index=2, text='0')
    assert _numbered(result) == ['1. Gamma', '2. Alpha', '3. Beta']
    assert _line_after(result, '2. Alpha') == '   alpha note'


def test_a_move_down_to_the_last_position_keeps_every_owners_note_with_it():
    """plan_execute.py:175-184: move Alpha to the last position of a plan whose
    every step owns a note. Before the fix Gamma's note '   c' is dropped below
    the moved Alpha line (stale ``si[dst]`` off by one after the pop). The moved
    step's own note '   a' is left behind by the known separate defect and is
    not asserted on here."""
    plan = '1. Alpha\n   a\n2. Beta\n   b\n3. Gamma\n   c'
    result = plan_execute.edit_plan(plan, 'move', index=0, text='2')
    numbered = _numbered(result)
    assert numbered == ['1. Beta', '2. Gamma', '3. Alpha']
    assert _line_after(result, '1. Beta') == '   b'
    assert _line_after(result, '2. Gamma') == '   c'
    lines = result.split('\n')
    assert lines.index(numbered[-1]) == max(
        i for i, ln in enumerate(lines) if re.match(STEP_RE, ln))
