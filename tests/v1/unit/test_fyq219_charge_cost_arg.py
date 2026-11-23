"""fyq219 probe (Q361): memory.charge() books the cost of the call it is handed,
not whatever the module global last held. Strict xfail until charge() takes
the cost as an argument.
"""
import pytest

from claude_sessions import memory


@pytest.mark.xfail(strict=True, reason="charge() takes no cost argument: it reads the module global last_call_cost, so the caller cannot say which call it books")
def test_fyq219_charge_books_the_cost_it_is_given():
    mem = {}
    assert memory.charge(mem, 0.25) == 0.25
    assert mem['cost_usd_total'] == 0.25
