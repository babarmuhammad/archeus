"""fyq1112 triage of the Qwen review T-2567: items 4b (kinds), 7b (CLI boolean query)."""
import pytest

from archeus.cli import _api
from archeus.core.domain import entities


def test_a_float_kind_accepts_numbers_and_refuses_bool_and_text():
    ok = entities._KIND_OK['float']
    assert ok(1.5) and ok(2) and ok(0.0)
    assert not ok(True) and not ok('1.5') and not ok(None)


@entities.entity
class _Typo(entities.Entity):
    _TYPED = {'x': 'flaot'}
    x: str = ''


def test_an_unknown_kind_name_is_a_value_error_naming_the_field():
    with pytest.raises(ValueError, match='unknown kind'):
        _Typo.refuse_wrong_types({'x': 'a'})


def test_a_float_field_is_refused_a_text_value_by_its_kind():
    @entities.entity
    class _Cost(entities.Entity):
        _TYPED = {'cost': 'float'}
        cost: float = 0.0

    _Cost.refuse_wrong_types({'cost': 1.25})
    with pytest.raises(ValueError, match='cost'):
        _Cost.refuse_wrong_types({'cost': 'x'})


def test_a_boolean_query_flag_is_sent_as_1_or_0_and_other_values_are_refused():
    assert _api.endpoints.list_route_decisions(latest=True) == '/v1/route-decisions?latest=1'
    assert _api.endpoints.list_route_decisions(latest=False) == '/v1/route-decisions?latest=0'
    assert _api.endpoints.list_route_decisions() == '/v1/route-decisions'
    for bad in ('false', '1', 'yes', 0):
        with pytest.raises(TypeError):
            _api.endpoints.list_route_decisions(latest=bad)
