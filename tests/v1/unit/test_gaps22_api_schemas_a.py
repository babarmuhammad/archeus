"""T-1714: validation branches of `archeus/api/schemas.py` that no test pins yet.

Each probe calls `schemas.validate` on a literal payload and asserts the refusal's field
path and message, or that a boundary value is taken. Already pinned elsewhere and left out:
the 129-character key over HTTP (integration/test_api_audit_fixes.py), the bool, float and
string type matrix, closed and open types, the dotted path of a nested object, the UTF-8
check on a synthetic schema, and the empty idempotency key (refused by server.py, not here).
Nothing here touches the OS, the clock, a process or the network.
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


MISSION = {'title': 't', 'objective': 'o'}
CRITERION_OK = {'text': 'ok', 'check': 'automatic'}
TASK = {'key': 'a', 'title': 't', 'kind': sorted(entities.TASK_KINDS)[0]}


@pytest.mark.parametrize('schema,base', [
    (schemas.CREATE_MISSION, MISSION),
    (schemas.CREATE_PROJECT, {'name': 'p', 'root_paths': []}),
    (schemas.KEYED, {}),
    (schemas.KEYED_VERSIONED, {}),
], ids=['mission', 'project', 'keyed', 'versioned'])
def test_an_idempotency_key_is_taken_at_128_characters_and_refused_at_129(schema, base):
    schemas.validate(dict(base, idempotency_key='k' * 128), schema)
    _refuses(schema, dict(base, idempotency_key='k' * 129), 'idempotency_key',
             'is longer than 128 characters')


def test_a_lone_surrogate_in_the_idempotency_key_is_refused_on_a_real_command_body():
    _refuses(schemas.CREATE_MISSION, dict(MISSION, idempotency_key='\ud800'),
             'idempotency_key', 'is not valid text')


def test_a_lone_surrogate_in_a_nested_criterion_names_the_element_that_carries_it():
    body = dict(MISSION, idempotency_key='k', success_criteria=[
        CRITERION_OK, {'text': 'bad\udc80', 'check': 'automatic'}])
    _refuses(schemas.CREATE_MISSION, body, 'success_criteria[1].text', 'is not valid text')


@pytest.mark.parametrize('value', [
    {'bad\ud800': 1},
    {'a': ['x', '\udfff']},
], ids=['key', 'deep-value'])
def test_a_lone_surrogate_inside_an_open_object_is_refused_as_text(value):
    _refuses(schemas.SIMULATE, {'action': value}, 'action', 'is not valid text')


@pytest.mark.parametrize('value', [0, 1.5, 'x', '', [], [{}], True, False],
                         ids=['zero', 'float', 'str', 'empty-str', 'list', 'list-of-obj',
                              'true', 'false'])
def test_a_body_that_is_not_an_object_is_refused_with_no_field_named(value):
    err = _refuses(schemas.CREATE_MISSION, value, None, 'must be an object')
    assert str(err).startswith('body: '), str(err)


@pytest.mark.parametrize('value,field,why', [
    ([True], 'requirements_met[0]', 'must be a string'),
    ([1.0], 'requirements_met[0]', 'must be a string'),
    (['ok', 2], 'requirements_met[1]', 'must be a string'),
], ids=['bool', 'float', 'second-item'])
def test_a_typed_string_array_refuses_a_bool_or_number_item(value, field, why):
    body = {'verdict': 'accept', 'idempotency_key': 'k', 'requirements_met': value}
    _refuses(schemas.USER_REVIEW, body, field, why)


@pytest.mark.parametrize('items,field,why', [
    (['automatic'], 'success_criteria[0]', 'must be an object'),
    ([['text']], 'success_criteria[0]', 'must be an object'),
    ([None], 'success_criteria[0]', 'is required'),
], ids=['string', 'list', 'null'])
def test_an_array_of_objects_refuses_an_item_of_another_shape(items, field, why):
    body = dict(MISSION, idempotency_key='k', success_criteria=items)
    _refuses(schemas.CREATE_MISSION, body, field, why)


def test_a_required_key_missing_inside_an_array_item_is_named_with_its_index():
    body = dict(MISSION, idempotency_key='k', success_criteria=[{'text': 'x'}])
    _refuses(schemas.CREATE_MISSION, body, 'success_criteria[0].check', 'is required')


def test_a_required_key_missing_inside_a_nullable_object_is_named_with_its_parent():
    body = {'text': 't', 'idempotency_key': 'k', 'confirm': {}}
    _refuses(schemas.POST_MESSAGE, body, 'confirm.message_id', 'is required')


@pytest.mark.parametrize('task,field', [
    (dict(TASK, model='x'), 'tasks[0].model'),
    (dict(TASK, acceptance=[dict(CRITERION_OK, extra=1)]), 'tasks[0].acceptance[0].extra'),
], ids=['task', 'acceptance-item'])
def test_an_unknown_key_inside_a_closed_item_of_a_request_array_is_refused(task, field):
    _refuses(schemas.EDIT_PLAN, {'tasks': [task], 'idempotency_key': 'k'}, field,
             'is not a known field')


@pytest.mark.parametrize('estimate', [1.0, True, '2'], ids=['float', 'bool', 'str'])
def test_an_integer_inside_a_request_array_item_takes_no_float_bool_or_string(estimate):
    body = {'tasks': [dict(TASK, estimate=estimate)], 'idempotency_key': 'k'}
    _refuses(schemas.EDIT_PLAN, body, 'tasks[0].estimate', 'must be an integer')
    ok = {'tasks': [dict(TASK, estimate=3)], 'idempotency_key': 'k'}
    schemas.validate(ok, schemas.EDIT_PLAN)


@pytest.mark.xfail(strict=True, reason=(
    'archeus/core/domain/shapes.py:_text takes any float inside an open object, so NaN and '
    'Infinity pass the request boundary; RFC 8259 has no such number, and server.py:402 '
    'json.loads accepts them by default'))
@pytest.mark.parametrize('value', [float('nan'), float('inf'), float('-inf')],
                         ids=['nan', 'inf', 'neg-inf'])
def test_a_non_finite_number_is_refused_inside_an_open_object(value):
    _refuses(schemas.SIMULATE, {'action': {'amount': value}}, 'action')


def test_a_deeply_nested_open_object_is_walked_without_a_recursion_error():
    deep = []
    for _ in range(10000):
        deep = [deep]
    schemas.validate({'action': {'x': deep}}, schemas.SIMULATE)
