"""A small JSON-Schema subset, and its validator: the one both the route
boundary (archeus/api/schemas.py, with its named TYPES) and Core's validation of
a model's structured output (ADR-0006, ADR-0022) check shapes with.

    {'type': 'object', 'properties': {...}, 'required': [...]}  (no extra keys
                                                               unless 'open')
    {'type': 'string' | 'integer' | 'number' | 'boolean', 'enum'?: [...]}
    {'type': 'array', 'items': <schema>, 'maxItems'?: n}
    {'ref': '<name in types>'}          a named type
    'nullable': True                    also accepts null
    'maxLength': n                      on a string
    'pattern': regex                    on a string, the whole value must match
    'minimum': n, 'maximum': n          on an integer, inclusive
"""
import math
import re


class Invalid(ValueError):
    def __init__(self, field, why):
        super().__init__('%s: %s' % (field or 'body', why))
        self.field, self.why = field, why


_PY = {'string': str, 'integer': int, 'number': (int, float), 'boolean': bool, 'array': list,
       'object': dict}


def validate(value, schema, field=None, types=None):
    """Raise Invalid(field, why) when *value* does not have *schema*'s shape."""
    if value is None and schema.get('nullable'):       # also a nullable named type
        return
    if 'ref' in schema:
        return validate(value, (types or {})[schema['ref']], field, types)
    if value is None:
        if schema.get('nullable'):
            return
        raise Invalid(field, 'is required' if field else 'a JSON object is required')
    t = schema.get('type')
    if t not in _PY:
        raise Invalid(field, 'the schema names no usable type: %r' % (t,))
    ok = isinstance(value, _PY[t]) and not (t in ('integer', 'number')
                                            and isinstance(value, bool))
    if not ok:
        raise Invalid(field, 'must be %s %s' % ('an' if t[0] in 'aeiou' else 'a', t))
    if 'enum' in schema and value not in schema['enum']:
        raise Invalid(field, 'must be one of %s' % ', '.join(map(str, schema['enum'])))
    if t == 'number' and isinstance(value, float) and not math.isfinite(value):
        raise Invalid(field, 'is not a finite number')
    if t == 'integer' and not -2 ** 63 <= value < 2 ** 63:
        raise Invalid(field, 'is outside the 64-bit integer range')
    if t == 'integer':
        lo, hi = schema.get('minimum', value), schema.get('maximum', value)
        if not (isinstance(lo, (int, float)) and isinstance(hi, (int, float))) \
                or isinstance(lo, bool) or isinstance(hi, bool):
            raise Invalid(field, 'the schema bounds are not numbers')
        if not lo <= value <= hi:
            raise Invalid(field, 'is outside %s to %s' % (schema.get('minimum'), schema.get('maximum')))
    if t == 'string':
        try:
            value.encode('utf-8')          # a lone surrogate is not text any file or process takes
        except UnicodeEncodeError:
            raise Invalid(field, 'is not valid text') from None
        if 'maxLength' in schema and len(value) > schema['maxLength']:
            raise Invalid(field, 'is longer than %d characters' % schema['maxLength'])
        if 'pattern' in schema and not re.fullmatch(schema['pattern'], value):
            raise Invalid(field, 'does not match the required form')
    if t == 'array':
        if 'items' not in schema:
            raise Invalid(field, 'an array schema names no items')
        if 'maxItems' in schema and len(value) > schema['maxItems']:
            raise Invalid(field, 'has more than %d items' % schema['maxItems'])
        for i, item in enumerate(value):
            validate(item, schema['items'], '%s[%d]' % (field or '', i), types)
    if t == 'object' and 'properties' in schema:
        props = schema['properties']
        for name in schema.get('required', ()):
            if name not in value:
                raise Invalid(name if field is None else '%s.%s' % (field, name), 'is required')
        for name, v in value.items():
            sub = name if field is None else '%s.%s' % (field, name)
            if name not in props:
                if schema.get('open'):
                    continue
                raise Invalid(sub, 'is not a known field')
            validate(v, props[name], sub, types)
    if t == 'object' and (schema.get('open') or 'properties' not in schema):
        _text(value, field)             # content no property above checked


def _text(value, field):
    todo = [value]
    while todo:
        x = todo.pop()
        if isinstance(x, str):
            try:
                x.encode('utf-8')
            except UnicodeEncodeError:
                raise Invalid(field, 'is not valid text') from None
        elif isinstance(x, float) and not math.isfinite(x):
            raise Invalid(field, 'is not a finite number')
        elif isinstance(x, dict):
            todo.extend(x)
            todo.extend(x.values())
        elif isinstance(x, list):
            todo.extend(x)
