"""Codex finding 2 (CODEX-REVIEW-design-isolation2): grant validation must check every
BrokerLimits field of the binding and of Core policy as a well-formed value before any
comparison. A NaN ceiling makes `>` false, so it used to pass the upper-bound check and
then disable the response cap. Counts: positive int, bool excluded. Durations: finite
positive number. Refused, never clamped."""

import math

import pytest

from . import test_provider_broker as P
from archeus.node import broker as B

COUNTS = ('max_requests', 'max_headers', 'max_header_bytes', 'max_body', 'concurrent',
          'max_response')
DURATIONS = ('idle_s', 'deadline_s')
BAD = [float('nan'), float('inf'), float('-inf'), 0, 0.0, -1, -1.5, True, False,
       '5', 'x', None, 1.5, [3]]


def _bad_for(field):
    """The bad values that a field must refuse, its type included."""
    if field in COUNTS:
        return [v for v in BAD if not (type(v) is int and v > 0)] + [1.5, 2.0]
    return [v for v in BAD if not (type(v) in (int, float) and math.isfinite(v) and v > 0)]


@pytest.mark.parametrize('field', COUNTS + DURATIONS)
def test_binding_limit_that_is_not_well_formed_is_refused(field):
    b, _ = P.broker()
    for value in _bad_for(field):
        bd = P.binding(limits=B.BrokerLimits(**dict({'max_requests': 3}, **{field: value})))
        with pytest.raises(B.Refused) as raised:
            b.issue(bd)
        assert raised.value.status == 403, (field, value)
    assert b.transport.created == [] and b._grants == {}


@pytest.mark.parametrize('field', COUNTS + DURATIONS)
def test_core_policy_limit_that_is_not_well_formed_refuses_every_grant(field):
    for value in _bad_for(field):
        b, _ = P.broker(limits=B.BrokerLimits(**dict({'max_requests': 100}, **{field: value})))
        with pytest.raises(B.Refused) as raised:
            b.issue(P.binding())
        assert raised.value.status == 403, (field, value)
        assert b.transport.created == [], (field, value)


def test_nan_max_response_in_binding_is_the_codex_trigger():
    b, _ = P.broker()
    with pytest.raises(B.Refused):
        b.issue(P.binding(limits=B.BrokerLimits(max_requests=3, max_response=float('nan'))))


@pytest.mark.parametrize('field,value', [('idle_s', 5), ('deadline_s', 2.5),
                                         ('max_response', 7), ('max_headers', 10)])
def test_well_formed_limit_at_or_below_policy_still_issues(field, value):
    b, _ = P.broker()
    _, token, _ = P.issued(b, limits=B.BrokerLimits(**dict({'max_requests': 3}, **{field: value})))
    assert token


POLICY = B.BrokerLimits(max_requests=100)


@pytest.mark.parametrize('field', COUNTS + DURATIONS)
def test_binding_above_core_policy_is_refused_naming_the_field(field):
    b, _ = P.broker(limits=POLICY)
    bd = P.binding(limits=B.BrokerLimits(**{'max_requests': 3, field: getattr(POLICY, field) * 2}))
    with pytest.raises(B.Refused) as raised:
        b.issue(bd)
    assert raised.value.status == 403
    assert field in str(raised.value), field
    assert b.transport.created == [] and b._grants == {}


@pytest.mark.parametrize('field', COUNTS + DURATIONS)
def test_binding_at_core_policy_still_issues(field):
    b, _ = P.broker(limits=POLICY)
    _, token, _ = P.issued(b, limits=B.BrokerLimits(**{'max_requests': 3,
                                                       field: getattr(POLICY, field)}))
    assert token
