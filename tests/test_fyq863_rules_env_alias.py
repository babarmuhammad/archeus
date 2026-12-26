from archeus.core.policy import rules as R
from archeus.core.domain.actions import Action


def test_singular_environment_boundary_is_matched_exactly_not_globbed():
    a = Action(action_class='exec', target='task:t1', environment='dev', argv=['ls'])
    assert R.check_boundary({'environment': ['de*']}, a, 'action') == \
        {'checked': [], 'deferred': [], 'outside': ['environment']}
