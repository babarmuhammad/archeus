"""fyq641: refused_component refuses a name that holds a forward slash.

On Windows '/' separates path parts just as '\' does, so a component that
still carries one is not a plain file name there. _UNSAFE forbade every other
Windows metacharacter but not this one. Current callers split on '/' first,
so the gap is reachable only by a direct call; the test pins the contract.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from archeus.infra import paths


@pytest.mark.parametrize('name', ['a/b', '/etc', 'x/'], ids=['inner', 'leading', 'trailing'])
def test_a_name_with_a_forward_slash_is_refused(name):
    assert paths.refused_component(name) is True
