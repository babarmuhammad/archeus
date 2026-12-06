import inspect

import pytest

from archeus.core.application import authorization


# OWNER (T-3191): the action-stage policy context has no workdir. Threading
# `e.workdir or ExecPaths(e.id).work` into context() touches the pinned
# tests/v1/integration/test_gaps3_core_application_authorization_c.py and needs an
# owner call (owner-answers-r52.md 299/399 cover 8.3 short names, not this threading).
@pytest.mark.xfail(strict=True, reason='T-3191 OWNER: context() has no workdir parameter yet')
def test_the_action_stage_context_takes_the_execution_workdir():
    assert 'workdir' in inspect.signature(authorization.context).parameters
