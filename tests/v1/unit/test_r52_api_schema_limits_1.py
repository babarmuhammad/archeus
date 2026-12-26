"""R52 probes for the request schemas (archeus/api/schemas.py) against the entity limits they
meet (archeus/core/domain/entities.py): every integer property refuses a bool and a float
and takes its bounds inclusively; every string property with a declared cap refuses one
character over it; every enum property takes its exact values only; a closed object
names an unknown field; and an entity refusal reaches the reply as a 400, never a 500.
The tables are read from the schema objects, so a new property is covered without a new
test.
"""

from types import SimpleNamespace

import pytest

from archeus.api import schemas, server
from archeus.core.application import commands
from archeus.core.domain import entities, shapes


def _props(schema, path=()):
    """Every (path, property schema) of a route schema, nested objects and arrays included."""
    out = []
    if isinstance(schema, dict):
        if 'ref' in schema:
            return out
        for name, sub in (schema.get('properties') or {}).items():
            out.append((path + (name,), sub))
            out += _props(sub, path + (name,))
        if 'items' in schema:
            out += _props(schema['items'], path + ('[]',))
    return out


ROUTE_SCHEMAS = sorted({id(s): s for s in vars(schemas).values()
                        if isinstance(s, dict) and s.get('type') == 'object'}.values(),
                       key=repr)
INTEGERS = [(p, s) for sch in ROUTE_SCHEMAS for p, s in _props(sch) if s.get('type') == 'integer']
STRINGS_CAPPED = [(p, s) for sch in ROUTE_SCHEMAS for p, s in _props(sch)
                  if s.get('type') == 'string' and 'maxLength' in s]
ENUMS = [(p, s) for sch in ROUTE_SCHEMAS for p, s in _props(sch)
         if s.get('type') == 'string' and 'enum' in s]


@pytest.mark.parametrize('path,prop', INTEGERS, ids=['.'.join(p) for p, _ in INTEGERS])
def test_every_integer_property_refuses_a_bool_and_a_float(path, prop):
    for bad in (True, False, 1.0):
        with pytest.raises(shapes.Invalid):
            shapes.validate(bad, prop, 'field', types=schemas.TYPES)


@pytest.mark.parametrize('path,prop', STRINGS_CAPPED, ids=['.'.join(p) for p, _ in STRINGS_CAPPED])
def test_a_capped_string_takes_its_cap_and_refuses_one_character_over(path, prop):
    cap = prop['maxLength']
    # a patterned string (an absolute path, P24) takes a value of its form at the cap
    def of_length(n):
        return ('C:\\' + 'a' * (n - 3)) if 'pattern' in prop else 'a' * n
    shapes.validate(of_length(cap), prop, 'field', types=schemas.TYPES)
    with pytest.raises(shapes.Invalid):
        shapes.validate(of_length(cap + 1), prop, 'field', types=schemas.TYPES)


@pytest.mark.parametrize('path,prop', ENUMS, ids=['.'.join(p) for p, _ in ENUMS])
def test_an_enum_takes_its_exact_values_and_no_case_or_space_variant(path, prop):
    for v in prop['enum']:
        shapes.validate(v, prop, 'field', types=schemas.TYPES)
        for variant in (v.upper(), ' ' + v, v + ' ', v.capitalize()):
            if variant != v:
                with pytest.raises(shapes.Invalid):
                    shapes.validate(variant, prop, 'field', types=schemas.TYPES)


def test_a_closed_object_names_an_unknown_field_with_its_dotted_path():
    body = {'subject': {'kind': entities.CONTEXT_SUBJECTS[0], 'id': 'msn_1', 'extra': 1}}
    with pytest.raises(schemas.Invalid) as e:
        schemas.validate(body, schemas.CONTEXT_PREVIEW)
    assert (e.value.field, e.value.why) == ('subject.extra', 'is not a known field')


def test_a_mission_title_past_the_entity_cap_is_a_value_error_that_replies_400():
    class FakeTx:
        now = '2026-11-17T10:00:00.000Z'

        def insert(self, entity, actor=None):
            return SimpleNamespace(version=1)

        def append(self, event):
            return SimpleNamespace(seq=3)
    with pytest.raises(ValueError, match='longer than 200'):
        commands.create_mission(FakeTx(), actor=None, title='t' * 201, objective='o')
    status, code, _detail, _h = server.translate(ValueError('x'))
    assert (status, code) == (400, 'invalid_request')


def test_a_mission_objective_past_its_cap_is_refused_before_the_store_is_written():
    class NoWrite:
        now = '2026-11-17T10:00:00.000Z'

        def insert(self, *a, **k):
            raise AssertionError('written')

        def append(self, *a, **k):
            raise AssertionError('written')
    with pytest.raises(ValueError, match='longer than 10000'):
        commands.create_mission(NoWrite(), actor=None, title='t', objective='o' * 10_001)


def test_an_idempotency_key_of_128_characters_is_taken_and_129_is_refused():
    schemas.validate({'idempotency_key': 'k' * 128}, schemas.KEYED)
    with pytest.raises(schemas.Invalid):
        schemas.validate({'idempotency_key': 'k' * 129}, schemas.KEYED)
