"""fyq778 (Qwen T-9341 F8): an unknown decision must fail by name, not as a TypeError
comparing None with an int inside max()."""

import pytest

from archeus.core.application import authorization as A


def test_an_unknown_decision_is_named_in_the_error():
    with pytest.raises(KeyError, match='MAYBE'):
        A._overall([{'decision': 'ALLOW'}, {'decision': 'MAYBE'}])
