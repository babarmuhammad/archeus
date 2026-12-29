"""fyq1117 triage of the Qwen review T-2567, item 5: _TYPED covers the decision fields."""
import pytest

from archeus.core.domain import entities, ids
from archeus.core.domain.values import Ref


def test_a_policy_rule_match_and_boundary_must_be_dicts_or_none():
    entities.PolicyRule.refuse_wrong_types({'match': {'environment': 'prod'}, 'boundary': None})
    entities.PolicyRule.refuse_wrong_types({'match': None, 'boundary': {'max_usd': 1}})
    with pytest.raises(ValueError, match='PolicyRule.match is a dict'):
        entities.PolicyRule.refuse_wrong_types({'match': 'prod'})
    with pytest.raises(ValueError, match='PolicyRule.boundary is a dict'):
        entities.PolicyRule.refuse_wrong_types({'boundary': [1, 2]})


def test_a_policy_rule_with_a_text_match_is_refused_at_write():
    with pytest.raises(ValueError, match='PolicyRule.match is a dict'):
        entities.PolicyRule(id=ids.new_id('policy_rule'), scope_level='GLOBAL', action_class='x',
                            decision='DENY', scope_ref=None, source='builtin', match='prod')


def test_a_verification_subject_must_be_a_ref_and_criteria_a_list():
    entities.Verification.refuse_wrong_types({'subject': Ref('task', 'task_1'),
                                              'criteria': ({'index': 0},)})
    entities.Verification.refuse_wrong_types({'criteria': [{'index': 0}]})
    with pytest.raises(ValueError, match='Verification.subject is a ref'):
        entities.Verification.refuse_wrong_types({'subject': 'task_1'})
    with pytest.raises(ValueError, match='Verification.criteria is a list'):
        entities.Verification.refuse_wrong_types({'criteria': {'index': 0}})
    with pytest.raises(ValueError, match='Verification.criteria is a list'):
        entities.Verification.refuse_wrong_types({'criteria': None})


def test_a_route_decision_subject_source_must_be_refs_and_candidates_a_list():
    entities.RouteDecision.refuse_wrong_types({'subject': Ref('task', 'task_1'), 'source': None,
                                               'candidates': ({'harness_id': 'h'},)})
    with pytest.raises(ValueError, match='RouteDecision.subject is a ref'):
        entities.RouteDecision.refuse_wrong_types({'subject': 'task_1'})
    with pytest.raises(ValueError, match='RouteDecision.source is a ref'):
        entities.RouteDecision.refuse_wrong_types({'source': 'mission_1'})
    with pytest.raises(ValueError, match='RouteDecision.candidates is a list'):
        entities.RouteDecision.refuse_wrong_types({'candidates': {'harness_id': 'h'}})


def test_a_route_decision_with_a_text_subject_is_refused_at_write():
    with pytest.raises(ValueError, match='RouteDecision.subject is a ref'):
        entities.RouteDecision(id=ids.new_id('route_decision'), subject='task_1')


def test_a_ref_is_accepted_in_its_wire_form_from_a_stored_row():
    wire = {'id': 'tsk_01ABC', 'kind': 'task'}
    entities.RouteDecision.refuse_wrong_types({'subject': wire, 'source': wire})
    entities.Verification.refuse_wrong_types({'subject': wire})


@pytest.mark.parametrize('bad', [
    {'id': 'tsk_01ABC'},
    {'id': 'tsk_01ABC', 'kind': 'task', 'extra': 1},
    {'id': 7, 'kind': 'task'},
    {'id': '', 'kind': 'task'},
    'tsk_01ABC',
    None,
])
def test_a_ref_in_any_other_form_is_refused(bad):
    with pytest.raises(ValueError, match='RouteDecision.subject is a ref'):
        entities.RouteDecision.refuse_wrong_types({'subject': bad})


def test_a_tuple_is_a_list_for_candidates_and_criteria():
    entities.RouteDecision.refuse_wrong_types({'candidates': ({'harness_id': 'h'},)})
    entities.Verification.refuse_wrong_types({'criteria': ({'index': 0},)})
