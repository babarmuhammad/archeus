"""R52 probes for archeus/core/brain/intent.py check(): the reply's own rules beyond its
schema, on replies whose shapes the schema already allows (the schema is what refuses
wrong types, and check is only called after it). Covered already by the intent tests,
which name the blank title and objective refusals; these name the other checks. Facts
are plain dicts, so no database and no model.
"""

from archeus.core.brain import intent as brain

FACTS = {
    'p1': {'kind': 'project', 'id': 'prj_1'},
    'm1': {'kind': 'mission', 'id': 'msn_1', 'state': 'EXECUTING'},
    'd1': {'kind': 'decision', 'id': 'dec_1', 'state': 'ACTIVE'},
}


def _reply(**kw):
    d = {'kind': 'new_work', 'title': 'Add a flag', 'objective': 'a --flag', 'target': None,
         'project': 'p1', 'mentions': [], 'requirements': [], 'constraints': [],
         'ambiguities': [], 'conflicts': [], 'feedback': None, 'answer': None,
         'confidence': None}
    d.update(kw)
    return d


def test_a_well_formed_new_work_reply_has_no_problems():
    assert brain.check(_reply(), FACTS) == []


def test_a_confidence_outside_zero_to_one_is_a_problem_and_none_is_not():
    assert brain.check(_reply(confidence=1.5), FACTS) == ['confidence is 0..1']
    assert brain.check(_reply(confidence=None), FACTS) == []


def test_a_project_handle_that_is_not_a_project_is_named_as_unknown():
    got = brain.check(_reply(project='m1'), FACTS)
    assert got == ["project: 'm1' is not a project handle"]


def test_a_continue_work_reply_must_name_its_open_mission():
    got = brain.check(_reply(kind='continue_work', target=None), FACTS)
    assert 'continue_work names the open mission it continues (target)' in got


def test_a_question_answer_claim_must_cite_something_and_cite_known_handles():
    no_cite = brain.check(_reply(kind='question', answer=[{'text': 'yes', 'refs': []}]), FACTS)
    assert 'answer[0] cites nothing' in no_cite
    bad = brain.check(_reply(kind='question', answer=[{'text': 'yes', 'refs': ['zzz']}]), FACTS)
    assert bad == ["answer[0].refs: 'zzz' is not a known handle"]


def test_a_question_with_no_claims_is_a_problem():
    assert brain.check(_reply(kind='question', answer=[]), FACTS) == [
        'a question is answered in claims']


def test_a_resource_directive_must_name_an_account_or_a_harness():
    empty = brain.check(_reply(resource_directive={'prefer': {}, 'forbid': {}}), FACTS)
    assert empty == ['a resource_directive names an account or harness']
    named = brain.check(_reply(resource_directive={'prefer': {'harnesses': ['claude_code']},
                                                   'forbid': {}}), FACTS)
    assert named == []


def test_a_preference_must_carry_feedback():
    assert brain.check(_reply(kind='preference', feedback=None), FACTS) == [
        'preference carries its feedback']
