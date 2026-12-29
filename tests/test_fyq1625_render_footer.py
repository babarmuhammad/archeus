"""fyq1625 (triage T-9485 row 4): the provenance footer survives an overflowing body.

The footer used to join the body before the cap, and the cap keeps the head, so a long
checkpoint or brief lost the line that says where it came from. The body is capped and
the footer goes after it.
"""

from archeus.core.domain import entities, ids
from archeus.core.sessions import render


def _cp(**kw):
    base = dict(id=ids.new_id('checkpoint'), execution_id=ids.new_id('execution'),
                mission_id=ids.new_id('mission'), task_id=ids.new_id('task'),
                trigger='pressure', objective='o', plan_version=2, as_of_seq=5,
                next_action='push on')
    return entities.Checkpoint(**dict(base, **kw))


def _brief(**kw):
    b = {'session': {'id': 'ses_1', 'harness_id': 'fake_a', 'model': None, 'last_seen_seq': 3},
         'as_of_seq': 9, 'mission': None, 'changes': {'groups': [], 'count': 0},
         'open_problems': [], 'missing': [],
         'context': {'package_id': None, 'as_of_seq': None, 'rebuilt': False}}
    return dict(b, **kw)


def test_a_checkpoint_keeps_its_derived_line_when_the_body_overflows():
    text = render.checkpoint(_cp(objective='y' * (render.CHECKPOINT_CAP + 500)))
    assert 'omitted' in text
    assert text.rstrip().endswith('never from a transcript.')


def test_a_brief_keeps_its_footer_when_the_body_overflows():
    huge = {'groups': [{'ref': {'kind': 'mission', 'id': 'mis_1'},
                        'headline': 'x' * (render.ARTIFACT_CAP + 500), 'count': 1}], 'count': 1}
    text = render.brief(_brief(changes=huge))
    assert 'omitted' in text
    assert 'Rendered by Archeus at event 9' in text
