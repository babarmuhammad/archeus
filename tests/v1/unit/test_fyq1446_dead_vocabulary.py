"""Owner decision Q146, option 1 (card fyq1446): the state edges and the stop reason that no code fires are gone.

Each removed item was grepped at dd4d3e2f with zero firing sites (see
D:/Archeus/.collab/runs/triage-fyq1446.md). These pins keep them from coming back
without a firing site.
"""

from archeus.core.application import executions as X
from archeus.core.domain import entities, states
from archeus.core.execution import manager as M

REMOVED_EDGES = {
    ('task', 'RUNNING', 'BLOCKED', 'merge_conflict'),
    ('task', 'RUNNING', 'AWAITING_APPROVAL', 'action_needs_approval'),
    ('mission', 'UNDERSTANDING', 'BLOCKED', 'needs_clarification'),
}


def test_the_dead_edges_are_not_in_the_state_machines():
    live = {(m, f, to, t) for m in states.MACHINES
            for f, to, t, _g in states.edges(m) if t}
    assert not REMOVED_EDGES & live


def test_breaker_is_not_a_stop_reason_anywhere():
    assert 'breaker' not in entities.STOP_REASONS
    assert 'breaker' not in X.UNCHARGED
    assert 'breaker' not in M._NOW
