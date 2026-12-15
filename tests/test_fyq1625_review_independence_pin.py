"""fyq1625 (triage T-9485 row 2): pin the current independence answer for no executions.

`independent` answers True for an empty execution list. Whether a review with nothing
executed in the plan in force may count as independent is an owner question (review
policy), so this pins today's answer and changes nothing.
"""

from archeus.core.verification import reviewer


def test_no_executions_in_force_is_pinned_as_independent():
    assert reviewer.independent(('fake', 'acc_1', 'm-large'), []) is True
