"""fyq219 probe (Q361): memory.charge() books the cost of the call it is handed,
not whatever the module global last held. Strict xfail until charge() takes
the cost as an argument.
"""
import pytest

from claude_sessions import memory


def test_fyq219_charge_books_the_cost_it_is_given():
    mem = {}
    assert memory.charge(mem, 0.25) == 0.25
    assert mem['cost_usd_total'] == 0.25
