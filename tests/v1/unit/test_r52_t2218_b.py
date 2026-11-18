"""T-2218 · Qwen review F6 probe: server.translate() scrubs home paths only under the
`why` and `id` keys, so a home-shaped path in another free-text leaf reaches the body.

Built in-process: the application errors are real, no socket and no account home. The
home-shaped strings are assembled at runtime from fragments.
"""

import pytest

from archeus.api import server
from archeus.core.application import errors
from archeus.core.domain import ids
from archeus.core.domain.actions import Action
from archeus.core.domain.entities import PolicyDecision
from archeus.core.domain.guards import GuardResult

HOME_TAIL = '\\' + 'Users' + '\\' + 'ada' + '\\' + 'proj'
HOME = 'C:' + HOME_TAIL


def _policy_denied(reason):
    d = PolicyDecision(id=ids.new_id('policy_decision'), decision='DENY',
                       action=Action(action_class='destructive', target='task:t1'),
                       reason=reason)
    return errors.PolicyDenied(d, 't1')


def _guard_failed(reason):
    return errors.GuardFailed('mission', 'EXECUTING', 'VERIFYING', 'all_tasks_done',
                              GuardResult('all_tasks_done', False, reason))


@pytest.mark.parametrize('make', [
    pytest.param(lambda: _policy_denied('path ' + HOME + ' is outside the project root'),
                 id='policy-reason',
                 marks=pytest.mark.xfail(strict=True, reason=(
                     'F6: translate() scrubs only the why and id keys; PolicyDenied '
                     'reason keeps the home-shaped path in the 423 body'))),
    pytest.param(lambda: _guard_failed('the file ' + HOME + ' is missing'),
                 id='guard-reason',
                 marks=pytest.mark.xfail(strict=True, reason=(
                     'F6: translate() scrubs only the why and id keys; GuardFailed '
                     'reason keeps the home-shaped path in the 422 body'))),
])
def test_f6_a_home_path_in_a_reason_leaf_is_not_echoed(make):
    _status, _code, detail, _headers = server.translate(make())
    assert 'ada' not in str(detail)
