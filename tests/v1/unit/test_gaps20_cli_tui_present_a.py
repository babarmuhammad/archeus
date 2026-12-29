"""Round-23 gaps: present.is_done is true for the COMPLETED mission state and for nothing
else, including states the machine does not have. The parity cases pin three of these
rows; this sweeps every mission state."""

import pytest

from archeus.cli.tui import present
from archeus.core.domain import states


@pytest.mark.parametrize('state', states.states('mission'))
def test_is_done_only_for_completed(state):
    assert present.is_done('mission', state) is (state == 'COMPLETED')


def test_is_done_is_false_for_unknown_state_or_machine():
    assert present.is_done('mission', 'NOT_A_STATE') is False
    assert present.is_done('no-such-machine', 'COMPLETED') is False
