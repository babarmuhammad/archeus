"""check() reads every claim's refs, so a claim without a refs key must be a
reported problem, not a KeyError, for any kind; cites stay required only for questions.
Rig copied from tests/v1/unit/test_intent_units.py (not imported)."""

from archeus.core.brain import intent as brain

FULL = {'kind': 'new_work', 'title': 't', 'objective': 'o', 'desired_outcome': None,
        'target': None, 'project': 'p1',
        'mentions': [{'name': 'x', 'kind': 'person', 'ref': None}],
        'requirements': [{'text': 'r', 'origin': 'explicit'}], 'constraints': [],
        'ambiguities': [{'question': 'q', 'material': False}],
        'conflicts': [{'ref': 'k1', 'why': 'w'}], 'feedback': None, 'answer': None,
        'confidence': 0.5}

FACTS = {
    'p1': {'kind': 'project', 'id': 'prj_1'},
    'm1': {'kind': 'mission', 'id': 'msn_1', 'state': 'EXECUTING'},
    'm2': {'kind': 'mission', 'id': 'msn_2', 'state': 'COMPLETED'},
    'i1': {'kind': 'idea', 'id': 'ida_1', 'state': 'CAPTURED'},
    'k1': {'kind': 'knowledge_item', 'id': 'kno_1', 'state': 'CONFIRMED', 'ktype': 'DECISION',
           'source_kind': 'user'},
    'k2': {'kind': 'knowledge_item', 'id': 'kno_2', 'state': 'CANDIDATE', 'ktype': 'DECISION',
           'source_kind': 'import'},
    'k3': {'kind': 'knowledge_item', 'id': 'kno_3', 'state': 'CANDIDATE', 'ktype': 'DECISION',
           'source_kind': 'inspection'},
    'k4': {'kind': 'knowledge_item', 'id': 'kno_4', 'state': 'CONFIRMED', 'ktype': 'ENTITY',
           'source_kind': 'inspection'},
    'k5': {'kind': 'knowledge_item', 'id': 'kno_5', 'state': 'CANDIDATE', 'ktype': 'PREFERENCE'},
    'u1': {'kind': 'message', 'id': 'msg_1', 'cards': [
        {'type': 'knowledge', 'ref': {'kind': 'knowledge_item', 'id': 'kno_5'}}]},
    'u2': {'kind': 'message', 'id': 'msg_2', 'cards': []},
}


def test_an_answer_of_its_own_that_cites_an_unknown_handle_is_refused():
    got = brain.check(dict(FULL, answer=[{'text': 'x', 'refs': ['z9']}]), FACTS)
    assert got and any('answer[0].refs' in p for p in got), got


def test_an_answer_of_its_own_that_cites_a_real_handle_holds_and_resolves():
    reading = dict(FULL, answer=[{'text': 'x', 'refs': ['k1']}])
    assert brain.check(reading, FACTS) == []
    p = brain.resolve(reading, FACTS)
    assert p['answer'][0]['refs'] == [{'kind': 'knowledge_item', 'id': 'kno_1'}]


def test_a_question_still_owns_the_two_rules_it_has():
    got = brain.check({'kind': 'question'}, FACTS)
    assert got and any('a question is answered in claims' in p for p in got), got
    got = brain.check({'kind': 'question', 'answer': [{'text': 'x', 'refs': []}]}, FACTS)
    assert got and any('cites nothing' in p for p in got), got
    assert brain.check(FULL, FACTS) == []


def test_a_claim_with_no_refs_key_is_a_problem_and_not_a_crash():
    got = brain.check({'kind': 'question', 'answer': [{'text': 'x'}]}, FACTS)
    assert got and any('cites nothing' in p for p in got), got
