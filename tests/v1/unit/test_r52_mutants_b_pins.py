"""Pins for R52 fixes whose guard had no test (found by tools/mutate_r52_b.py).

The git branch long-option fix (fe71b2fa) matches a long option by its unambiguous
prefix, as git does; the probes in test_r52_core_execution_1.py only use -d and -fD.
"""

import os

import pytest

from archeus.core.execution import canonical as C

WD = os.path.abspath('workspace-root')
CTX = {'workdir': WD, 'branch': 'archeus/m/t', 'remotes': {'origin': 'github.com'}}


@pytest.mark.parametrize('cmd,cls', [
    ('git branch --delete old', 'destructive'), ('git branch --del old', 'destructive'),
    ('git branch --set-upstream-t=origin/main', 'write_repo')])
def test_a_git_branch_long_option_is_matched_by_its_prefix(cmd, cls):
    actions, _ = C.canonicalise('Bash', {'command': cmd}, CTX)
    assert [a.action_class for a in actions] == [cls]
