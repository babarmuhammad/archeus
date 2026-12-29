"""fyq695 OWNER pins: rulings that conflict with a review finding, held as strict xfail."""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from archeus.core.context import assemble as A


@pytest.mark.xfail(strict=True, reason='OWNER: test_fyq677_assemble.py:36 pins a missing snapshot '
                   'clock as elapsed; T-2510 F1 says it should defer, not expire')
def test_a_missing_snapshot_clock_does_not_expire_a_dated_item():
    assert A._elapsed('2026-01-01T00:00:00Z', None) is False
