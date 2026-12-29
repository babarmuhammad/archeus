import time

from archeus.core.application import executions


def test_a_naive_limit_whose_local_reading_predates_1970_does_not_raise():
    assert executions.limit_passed('1970-01-01T00:00:00', time.time()) is True
    assert executions.limit_passed('1960-06-01T00:00:00', time.time()) is True
