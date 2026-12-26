"""fyq1625 (triage T-9485 row 2): a review with nothing executed in the plan in force is
not independent (owner answer Q350, fyq1711; before that this pinned True).
"""

from archeus.core.verification import reviewer


def test_no_executions_in_force_is_not_independent():
    assert reviewer.independent(('fake', 'acc_1', 'm-large'), []) is False
