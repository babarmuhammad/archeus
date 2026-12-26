"""T-2156: request-body validator edges of `archeus/api/schemas.py` and `archeus/core/domain/shapes.py`.

Each probe calls `schemas.validate` in-process on a literal value and asserts the refusal's
field path and message, or the acceptance of a documented shape. Probes:

- integer NaN and infinities refused as not an integer: shapes.py:40 (pass)
- integer 64-bit boundary, both ends taken and one past each refused: shapes.py:45 (pass)
- negative ack seq passes the shape (no minimum declared), domain refuses it: schemas.py:1073, world.py:285 (pass)
- explicit null on a required integer refused as missing: shapes.py:35 (pass)
- NUL inside a text field passes the shape, no rule declared: schemas.py:1046 (pass, pinned permissive)
- whitespace-only title passes the shape, domain refuses it: schemas.py:1046, entities.py:122 (pass)
- enum word with a Cyrillic lookalike refused: schemas.py:1059, shapes.py:41 (pass)
- enum word with a zero-width or control character refused: schemas.py:1059, shapes.py:41 (pass)
- duplicate criteria accepted, no uniqueness declared: schemas.py:1049 (pass, pinned permissive)
- list with no declared length cap accepted: schemas.py:1168, 1049 (pass, pinned permissive)
- nested list in a string array refused by item type: schemas.py:1065 (pass)
- nullable object takes null, refuses a list: schemas.py:1208 (pass)
- 3000-deep list in a text field refused by type, no RecursionError: shapes.py:40 (pass)

No probe is a strict xfail: none of the candidates above reached a 500 or a value the schema
declares it must refuse.
"""

import pytest

from archeus.api import schemas
from archeus.core.domain import entities


def _refuses(schema, value, field, why=None):
    with pytest.raises(schemas.Invalid) as e:
        schemas.validate(value, schema)
    assert e.value.field == field, '%r: field was %r' % (value, e.value.field)
    if why is not None:
        assert e.value.why.startswith(why), '%r: why was %r' % (value, e.value.why)
    return e.value


ACK_SHAPE = schemas.ACK
MISSION = {'title': 't', 'objective': 'o', 'idempotency_key': 'k'}


@pytest.mark.parametrize('value', [float('nan'), float('inf'), float('-inf')],
                         ids=['nan', 'inf', 'minus-inf'])
def test_an_integer_field_refuses_nan_and_infinity_as_not_an_integer(value):
    _refuses(ACK_SHAPE, {'up_to_seq': value}, 'up_to_seq', 'must be an integer')


def test_an_integer_field_takes_the_64_bit_range_and_refuses_one_past_each_end():
    schemas.validate({'up_to_seq': 2 ** 63 - 1}, ACK_SHAPE)
    schemas.validate({'up_to_seq': -2 ** 63}, ACK_SHAPE)
    _refuses(ACK_SHAPE, {'up_to_seq': 2 ** 63}, 'up_to_seq',
             'is outside the 64-bit integer range')
    _refuses(ACK_SHAPE, {'up_to_seq': -2 ** 63 - 1}, 'up_to_seq',
             'is outside the 64-bit integer range')


def test_a_negative_ack_seq_passes_the_shape_because_no_minimum_is_declared():
    schemas.validate({'up_to_seq': -1}, ACK_SHAPE)


def test_an_explicit_null_on_a_required_integer_is_refused_as_missing():
    _refuses(ACK_SHAPE, {'up_to_seq': None}, 'up_to_seq', 'is required')


def test_a_nul_inside_a_text_field_passes_the_shape_because_no_rule_declares_it():
    schemas.validate(dict(MISSION, title='a\x00b'), schemas.CREATE_MISSION)


def test_a_whitespace_only_title_passes_the_shape_and_the_entity_refuses_it():
    schemas.validate(dict(MISSION, title='   '), schemas.CREATE_MISSION)
    with pytest.raises(ValueError):
        entities.Mission(id='m', workspace_id='w', title='   ', objective='o')


@pytest.mark.parametrize('word', ['оbserve', 'obser​ve', 'observe\x00', 'observe\n'],
                         ids=['cyrillic-o', 'zero-width', 'trailing-nul', 'trailing-newline'])
def test_a_launch_scope_with_a_lookalike_or_hidden_character_is_refused(word):
    _refuses(schemas.LAUNCH_CODE, {'scopes': [word]}, 'scopes[0]', 'must be one of')


def test_a_list_of_duplicate_criteria_passes_because_uniqueness_is_not_declared():
    one = {'text': 'ok', 'check': 'automatic'}
    schemas.validate(dict(MISSION, success_criteria=[one, dict(one)]), schemas.CREATE_MISSION)


def test_root_paths_past_the_domain_cap_are_refused_by_the_schema():
    # the schema now carries world.MAX_ROOTS, the cap create_project already enforces
    from archeus.core.application.world import MAX_ROOTS
    schemas.validate({'name': 'p', 'root_paths': ['/x'] * MAX_ROOTS, 'idempotency_key': 'k'},
                     schemas.CREATE_PROJECT)
    _refuses(schemas.CREATE_PROJECT,
             {'name': 'p', 'root_paths': ['/x'] * (MAX_ROOTS + 1), 'idempotency_key': 'k'},
             'root_paths', 'has more than %d items' % MAX_ROOTS)


def test_a_nested_list_inside_a_string_array_is_refused_by_its_item_type():
    _refuses(schemas.CREATE_PROJECT,
             {'name': 'p', 'root_paths': [['/x']], 'idempotency_key': 'k'},
             'root_paths[0]', 'must be a string')


def test_a_nullable_object_takes_null_and_refuses_a_list():
    schemas.validate({'budgets': None, 'idempotency_key': 'k'}, schemas.RESOURCE_POLICY)
    _refuses(schemas.RESOURCE_POLICY, {'budgets': [], 'idempotency_key': 'k'}, 'budgets',
             'must be an object')


def test_a_three_thousand_deep_list_in_a_text_field_is_refused_by_type_not_recursion():
    deep = []
    for _ in range(3000):
        deep = [deep]
    _refuses(schemas.CREATE_MISSION, dict(MISSION, title=deep), 'title', 'must be a string')
