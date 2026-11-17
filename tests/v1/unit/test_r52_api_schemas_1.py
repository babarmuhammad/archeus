"""R52 probes for archeus/api/schemas.py and archeus/core/domain/shapes.py: the request
body validator's handling of bool against integer and number, inclusive bounds and the
64-bit edge, dotted names for nested and missing fields, array item indexes, explicit
null on a required field, exact enum values, a non-object body, and text checks inside
open and untyped objects. Pure validator calls, plus one route call on a fake request.
"""

from types import SimpleNamespace

import pytest

from archeus.api import routes, schemas
from archeus.core.context.levels import LEVELS
from archeus.core.domain import entities, shapes


def _subject(kind=entities.CONTEXT_SUBJECTS[0]):
    return {'kind': kind, 'id': 'msn_1'}


@pytest.mark.parametrize('schema', [{'type': 'integer'}, {'type': 'number'},
                                    {'type': 'integer', 'enum': [1]}])
@pytest.mark.parametrize('value', [True, False])
def test_a_boolean_is_never_an_integer_or_a_number(schema, value):
    with pytest.raises(schemas.Invalid):
        shapes.validate(value, schema)


def test_an_integer_bound_is_inclusive_at_both_ends():
    schema = {'type': 'integer', 'minimum': 1, 'maximum': 5}
    for ok in (1, 5):
        shapes.validate(ok, schema)
    for bad in (0, 6):
        with pytest.raises(schemas.Invalid) as e:
            shapes.validate(bad, schema)
        assert e.value.why == 'is outside 1 to 5'


def test_the_sixty_four_bit_integer_edges_are_taken_and_one_past_is_not():
    schema = {'type': 'integer'}
    for ok in (-(2 ** 63), 2 ** 63 - 1):
        shapes.validate(ok, schema)
    for bad in (2 ** 63, -(2 ** 63) - 1):
        with pytest.raises(schemas.Invalid) as e:
            shapes.validate(bad, schema)
        assert e.value.why == 'is outside the 64-bit integer range'


def test_a_nested_unknown_field_is_named_by_its_dotted_path():
    body = {'subject': dict(_subject(), extra=1)}
    with pytest.raises(schemas.Invalid) as e:
        schemas.validate(body, schemas.CONTEXT_PREVIEW)
    assert (e.value.field, e.value.why) == ('subject.extra', 'is not a known field')


def test_a_nested_missing_field_is_named_by_its_dotted_path():
    with pytest.raises(schemas.Invalid) as e:
        schemas.validate({'subject': {'kind': entities.CONTEXT_SUBJECTS[0]}},
                         schemas.CONTEXT_PREVIEW)
    assert (e.value.field, e.value.why) == ('subject.id', 'is required')


def test_an_array_item_error_names_its_index():
    body = {'subject': _subject(), 'levels': [LEVELS[0], 'L9']}
    with pytest.raises(schemas.Invalid) as e:
        schemas.validate(body, schemas.CONTEXT_PREVIEW)
    assert e.value.field == 'levels[1]'
    assert e.value.why.startswith('must be one of ')


def test_an_explicit_null_is_refused_for_a_required_field_that_is_not_nullable():
    with pytest.raises(schemas.Invalid) as e:
        schemas.validate({'subject': None}, schemas.CONTEXT_PREVIEW)
    assert (e.value.field, e.value.why) == ('subject', 'is required')
    schemas.validate({'subject': _subject(), 'query': None}, schemas.CONTEXT_PREVIEW)


def test_an_enum_is_matched_exactly_and_case_sensitively():
    key = {'idempotency_key': 'k1'}
    schemas.validate(dict(key, fallback='allow'), schemas.RESOURCE_POLICY)
    with pytest.raises(schemas.Invalid):
        schemas.validate(dict(key, fallback='ALLOW'), schemas.RESOURCE_POLICY)
    with pytest.raises(schemas.Invalid):
        schemas.validate(dict(key, consumption='Normal'), schemas.RESOURCE_POLICY)


def test_a_non_object_body_is_refused_with_no_field_name():
    with pytest.raises(schemas.Invalid) as e:
        schemas.validate([], schemas.CONTEXT_PREVIEW)
    assert (e.value.field, e.value.why) == (None, 'must be an object')


@pytest.mark.parametrize('kind,value,why', [('string', 5, 'must be a string'),
                                            ('integer', 'x', 'must be an integer'),
                                            ('boolean', 1, 'must be a boolean'),
                                            ('array', {}, 'must be an array')])
def test_a_value_of_the_wrong_type_says_which_type_it_needed(kind, value, why):
    with pytest.raises(schemas.Invalid) as e:
        shapes.validate(value, {'type': kind})
    assert e.value.why == why


def test_an_unknown_key_in_an_open_object_passes_but_its_text_is_still_checked():
    schema = {'type': 'object', 'open': True, 'properties': {'a': {'type': 'string'}}}
    shapes.validate({'a': 'x', 'b': 1}, schema)
    with pytest.raises(schemas.Invalid) as e:
        shapes.validate({'a': 'x', 'b': '\ud800'}, schema)
    assert e.value.why == 'is not valid text'


def test_a_typeless_object_schema_still_refuses_a_lone_surrogate_inside_it():
    with pytest.raises(schemas.Invalid) as e:
        shapes.validate({'k': ['ok', '\ud800']}, {'type': 'object'})
    assert e.value.why == 'is not valid text'
    shapes.validate(None, {'type': 'object', 'nullable': True})


def test_a_consolidation_of_zero_items_is_forwarded_for_the_domain_to_refuse():
    seen = {}

    def run(fn, kw, **_):
        seen.update(kw)
        return {'seq': 1}
    req = SimpleNamespace(body={'project_id': 'prj_1', 'max_items': 0}, run=run)
    routes.consolidate_knowledge(req)
    assert seen['max_items'] == 0


@pytest.mark.parametrize('body,want', [({'project_id': 'prj_1'}, 20),
                                       ({'project_id': 'prj_1', 'max_items': None}, 20),
                                       ({'project_id': 'prj_1', 'max_items': 7}, 7)])
def test_a_missing_or_null_consolidation_size_takes_the_default_of_twenty(body, want):
    seen = {}

    def run(fn, kw, **_):
        seen.update(kw)
        return {'seq': 1}
    routes.consolidate_knowledge(SimpleNamespace(body=body, run=run))
    assert seen['max_items'] == want
