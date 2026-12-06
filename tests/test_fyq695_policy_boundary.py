"""fyq695 (T-2510 F8): a boundary written as path_glob is contained like paths, not glob-matched."""

from archeus.core.domain.actions import Action
from archeus.core.policy import rules as R


def test_path_glob_boundary_refuses_an_absolute_path_outside_the_pattern():
    act = Action(action_class='write_repo', target='x', paths=('/etc/passwd',))
    out = R.check_boundary({'path_glob': ['/**']}, act, 'action')
    assert 'path_glob' in out['outside']
