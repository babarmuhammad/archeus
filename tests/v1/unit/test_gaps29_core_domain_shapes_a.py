"""T-3194 gaps29 probes for archeus/core/domain/shapes.py: `validate` documents exactly
one failure mode -- "Raise Invalid(field, why) when *value* does not have *schema*'s
shape" -- and every caller relies on it (archeus/api/schemas.py validates a body in one
line and the API turns Invalid into a 400; core/calls.py and the brain/planner paths
catch Invalid to mark an answer invalid and retry). But the *schema* side crashes: a
malformed schema escapes every `except Invalid` as a KeyError or TypeError, so the route
boundary answers 500 instead of refusing and naming the field.

Source slice under test: core/domain/shapes.py:31-70 at the current tip.

    31:    if 'ref' in schema:
    32:        return validate(value, (types or {})[schema['ref']], field, types)
    ...
    37:    t = schema['type']
    38:    ok = isinstance(value, _PY[t]) and not (t in ('integer', 'number')
    39:                                            and isinstance(value, bool))
    ...
    48:    if t == 'integer' and not schema.get('minimum', value) <= value <= schema.get('maximum', value):
    49:        raise Invalid(field, 'is outside %s to %s' % (...))
    ...
    57:    if t == 'array':
    60:        for i, item in enumerate(value):
    61:            validate(item, schema['items'], '%s[%d]' % (field or '', i), types)

Branches selected (the four schema-shape guards, all inside `validate`):

  * :32 `(types or {})[schema['ref']]`            KeyError: 'Nope'   -> unknown named type
  * :37 `schema['type']` / :38 `_PY[t]`           KeyError: 'type' / KeyError: 'str'
  * :48 the chained bounds comparison             TypeError: '<=' not supported between
                                                        NoneType and int
  * :61 `schema['items']`                         KeyError: 'items'  -> array with no items

Mostly a *shipped* schema that reached one of these lines would already be crashing its
own tests (the whole api table is walked for exactly that by
tests/v1/unit/test_gaps_api_schemas.py:566), so these probes convert a crash into the one
error type the design says `validate` raises, naming the field (what a 400 must carry) and
the schema as the culprit. ONE exception, reported rather than worked around: the `ref`
branch is pinned as a crash by tests/v1/unit/test_gaps_api_schemas.py:558-563
(`pytest.raises(KeyError)` on `{'ref': 'NoSuchType'}`, "a programmer error, not a
refusal"), and that file is out of this card's scope, so its guard is NOT in the source
edit and probe 4 stays `xfail(strict=True)` on that pin. The other three guards are in.
Pure units: hand-written schemas and values, the way tests/v1/unit/test_r52_api_schemas_1.py
does it. No database, no request, no adapter.
"""

import pytest

from archeus.core.domain import shapes

FIELD = 'q'


def _schema_fault(schema, value, field=FIELD, types=None):
    """`validate` must refuse this schema as an Invalid that names the field."""
    with pytest.raises(shapes.Invalid) as e:
        shapes.validate(value, schema, field, types)
    assert e.value.field == field                       # what the 400 must carry
    assert field in str(e.value)
    assert str(e.value) == '%s: %s' % (field, e.value.why)   # Invalid's own format
    assert 'schema' in e.value.why                       # the schema is the culprit
    return e.value


def test_a_schema_that_names_no_type_is_refused_as_a_schema_fault():
    # shapes.py:37 `t = schema['type']` raises KeyError: 'type' today.
    # A schema with neither 'type' nor 'ref' cannot be checked, and must say so.
    _schema_fault({'enum': ['a', 'b']}, 'a')


def test_an_unknown_type_name_is_refused_as_a_schema_fault():
    # shapes.py:37/38 raise KeyError: 'str' (an unknown name) and KeyError: 'type'
    # (the key the schema never wrote) today.
    _schema_fault({'type': 'str'}, 'a')
    _schema_fault({'typpe': 'string'}, 'a')


def test_an_array_schema_that_names_no_items_is_refused():
    # shapes.py:61 `schema['items']` raises KeyError: 'items' today.
    # {'type': 'array', 'items': <schema>} stays the only usable array schema;
    # maxItems alone is not a shape.
    _schema_fault({'type': 'array'}, [1])
    _schema_fault({'type': 'array', 'maxItems': 3}, ['a'])


@pytest.mark.xfail(strict=True, reason="blocked: the ref branch is pinned as a crash by "
                   "tests/v1/unit/test_gaps_api_schemas.py:558-563 "
                   "(pytest.raises(KeyError) on {'ref': 'NoSuchType'}), a file this card "
                   "does not edit, so shapes.py:32 keeps indexing TYPES with no default")
def test_an_unknown_named_type_is_refused_as_a_schema_fault():
    # shapes.py:32 `(types or {})[schema['ref']]` raises KeyError: 'Nope' today.
    _schema_fault({'ref': 'Nope'}, 'a', types={'Other': {'type': 'string'}})


def test_non_numeric_bounds_are_refused_as_a_schema_fault():
    # shapes.py:48 `schema.get('minimum', value) <= value` raises TypeError today
    # ('<=' not supported between instances of 'NoneType' and 'int').
    _schema_fault({'type': 'integer', 'minimum': None}, 5)
    _schema_fault({'type': 'integer', 'maximum': None}, 5)
    _schema_fault({'type': 'integer', 'minimum': '1'}, 5)
    # a boolean bound is not a number either: today it is compared as 1/0 and the
    # refusal says 'is outside None to True', which names neither the field's problem
    # nor the schema, so this branch is refused as a schema fault too.
    _schema_fault({'type': 'integer', 'maximum': True}, 5)
    # A *missing* bound keeps today's behaviour exactly: no bound is applied.
    shapes.validate(5, {'type': 'integer'}, FIELD)
    shapes.validate(5, {'type': 'integer', 'minimum': 1}, FIELD)
    shapes.validate(5, {'type': 'integer', 'maximum': 9}, FIELD)


def test_everything_valid_still_validates():
    """The guard set for the fix: what is well-shaped keeps working exactly as today."""
    types = {'Tag': {'type': 'string', 'maxLength': 4}}
    schema = {'type': 'object',
              'properties': {
                  'name': {'type': 'string', 'maxLength': 5},
                  'kind': {'type': 'string', 'enum': ['a', 'b']},
                  'note': {'type': 'string', 'nullable': True},
                  'count': {'type': 'integer', 'minimum': 1, 'maximum': 5},
                  'tags': {'type': 'array', 'items': {'ref': 'Tag'}, 'maxItems': 2}},
              'required': ['name', 'kind']}
    body = {'name': 'abcd', 'kind': 'a', 'note': None, 'count': 3, 'tags': ['x', 'y']}
    shapes.validate(body, schema, FIELD, types)

    # an integer with real minimum/maximum accepts both edges, refuses one past each
    bounded = {'type': 'integer', 'minimum': 1, 'maximum': 5}
    for ok in (1, 5):
        shapes.validate(ok, bounded, FIELD)
    for bad, why in ((0, 'is outside 1 to 5'), (6, 'is outside 1 to 5')):
        with pytest.raises(shapes.Invalid) as e:
            shapes.validate(bad, bounded, FIELD)
        assert (e.value.field, e.value.why) == (FIELD, why)
        assert str(e.value) == '%s: %s' % (FIELD, why)

    # the same array schema with no maxItems, and one with too many items
    arr = {'type': 'array', 'items': {'type': 'string'}}
    shapes.validate(['a', 'b'], arr, FIELD)
    with pytest.raises(shapes.Invalid) as e:
        shapes.validate(['a', 'b', 'c'], dict(arr, maxItems=2), FIELD)
    assert (e.value.field, e.value.why) == (FIELD, 'has more than 2 items')
    with pytest.raises(shapes.Invalid) as e:
        shapes.validate(['a', 2], arr, FIELD)
    assert (e.value.field, e.value.why) == ('%s[1]' % FIELD, 'must be a string')

    # the out-of-shape values above still raise Invalid with the same field/why
    for value, field, why in (
            (dict(body, name='abcdef'), 'q.name', 'is longer than 5 characters'),
            (dict(body, kind='c'), 'q.kind', 'must be one of a, b'),
            ({'name': 'a'}, 'q.kind', 'is required'),
            (dict(body, extra=1), 'q.extra', 'is not a known field'),
            (dict(body, count=0), 'q.count', 'is outside 1 to 5'),
            (dict(body, tags=['x', 'yyyyy']), 'q.tags[1]', 'is longer than 4 characters'),
    ):
        with pytest.raises(shapes.Invalid) as e:
            shapes.validate(value, schema, FIELD, types)
        assert (e.value.field, e.value.why) == (field, why)
        assert str(e.value) == '%s: %s' % (field, why)

    # a missing bound is still no bound at all (nothing new is applied to a plain integer)
    shapes.validate(10 ** 12, {'type': 'integer'}, FIELD)
