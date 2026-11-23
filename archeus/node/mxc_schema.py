"""A zero dependency checker for the JSON Schema subset the MXC policy schema is read with.

The schema is a reviewed artifact (hash pinned in `mxc_pins.json`); this module only
applies it. Anything the checker does not implement refuses the schema up front, so a
keyword is never silently ignored: a schema that needs more fails closed until a reviewed
change adds it here.
"""

import json
import math
import re

_ANNOTATIONS = frozenset(('$schema', '$id', '$comment', 'title', 'description', 'default',
                          'examples'))
_NAMED = ('properties', 'definitions', '$defs')
_ONE = ('items', 'additionalProperties')
_MANY = ('allOf', 'anyOf', 'oneOf')
_PLAIN = frozenset(('type', 'enum', 'const', 'required', 'minItems', 'maxItems', 'uniqueItems',
                    'minimum', 'maximum', 'minLength', 'maxLength', 'pattern', '$ref'))
_TYPES = {'object': dict, 'array': list, 'string': str, 'boolean': bool, 'null': type(None)}
_DEPTH = 64
_TOKEN = re.compile(r'\\.|\[(?:\\.|[^\\\]])*\]|\$')


class SchemaError(ValueError):
    pass


def _type_names(value):
    names = [value] if isinstance(value, str) else value
    return isinstance(names, list) and bool(names) and all(
        isinstance(n, str) and (n in _TYPES or n in ('integer', 'number')) for n in names)


def _audit(schema):
    if isinstance(schema, bool):
        return
    if not isinstance(schema, dict):
        raise SchemaError('a schema must be an object or a boolean')
    for key, value in schema.items():
        if key in ('enum', 'required') and not isinstance(value, list):
            raise SchemaError('%s must be a list' % key)
        if key == 'required' and not all(isinstance(name, str) for name in value):
            raise SchemaError('required must name properties')
        if key == 'type' and not _type_names(value):
            raise SchemaError('type must name JSON types')
        if key in ('minimum', 'maximum') and (
                type(value) not in (int, float)
                or (type(value) is float and not math.isfinite(value))):
            raise SchemaError('%s must be a finite number' % key)
        if key in ('minItems', 'maxItems', 'minLength', 'maxLength') and (
                type(value) is not int or value < 0):
            raise SchemaError('%s must be a non-negative integer' % key)
        if key == 'uniqueItems' and type(value) is not bool:
            raise SchemaError('uniqueItems must be a boolean')
        if key == 'pattern':
            try:
                re.compile(_ecma(value), re.ASCII)
            except (re.error, TypeError):
                raise SchemaError('pattern is not a valid regular expression') from None
        if key in _ANNOTATIONS or key in _PLAIN:
            continue
        if key in _NAMED and isinstance(value, dict):
            for sub in value.values():
                _audit(sub)
        elif key in _ONE:
            _audit(value)
        elif key in _MANY and isinstance(value, list):
            for sub in value:
                _audit(sub)
        else:
            raise SchemaError('schema keyword not implemented: %s' % key)
    for lo, hi in (('minItems', 'maxItems'), ('minLength', 'maxLength')):
        if lo in schema and hi in schema and schema[lo] > schema[hi]:
            raise SchemaError('%s is above %s, so no value can match' % (lo, hi))


def _type(value, name):
    if name == 'integer':
        return type(value) is int
    if name == 'number':
        return type(value) in (int, float)
    return type(value) is _TYPES[name] if name in _TYPES else False


def _ref(ref, root):
    parts = ref.split('/') if isinstance(ref, str) else []
    if len(parts) != 3 or parts[0] != '#' or parts[1] not in ('definitions', '$defs'):
        return False
    return root.get(parts[1], {}).get(parts[2], False)


def _plain(v, depth=0):
    if depth > _DEPTH:
        raise ValueError('nested deeper than the checker reads')
    if isinstance(v, float) and v.is_integer():
        return int(v)
    if isinstance(v, list):
        return [_plain(x, depth + 1) for x in v]
    if isinstance(v, dict):
        return {k: _plain(x, depth + 1) for k, x in v.items()}
    return v


def _same(a, b):
    try:
        return json.dumps(_plain(a), sort_keys=True) == json.dumps(_plain(b), sort_keys=True)
    except ValueError:
        return False


def _ecma(pattern):
    # Python's `$` also matches before a final newline; ECMA-262's (JSON Schema) does not
    return _TOKEN.sub(lambda m: r'\Z' if m.group() == '$' else m.group(), pattern)


def _ok(schema, value, root, depth):
    if depth > _DEPTH:
        return False
    if type(value) is float and not math.isfinite(value):
        return False
    if isinstance(schema, bool):
        return schema
    sub = lambda s, v: _ok(s, v, root, depth + 1)  # noqa: E731
    if '$ref' in schema and not sub(_ref(schema['$ref'], root), value):
        return False
    types = schema.get('type')
    if types is not None and not any(_type(value, t) for t in
                                     ([types] if isinstance(types, str) else types)):
        return False
    if 'enum' in schema and not any(_same(value, e) for e in schema['enum']):
        return False
    if 'const' in schema and not _same(value, schema['const']):
        return False
    if any(not sub(s, value) for s in schema.get('allOf', ())):
        return False
    if 'anyOf' in schema and not any(sub(s, value) for s in schema['anyOf']):
        return False
    if 'oneOf' in schema and sum(bool(sub(s, value)) for s in schema['oneOf']) != 1:
        return False
    if isinstance(value, dict):
        props = schema.get('properties', {})
        if any(k not in value for k in schema.get('required', ())):
            return False
        if any(k in props and not sub(props[k], v) for k, v in value.items()):
            return False
        extra = schema.get('additionalProperties', True)
        if any(k not in props and not sub(extra, v) for k, v in value.items()):
            return False
    if isinstance(value, list):
        if len(value) < schema.get('minItems', 0) or len(value) > schema.get('maxItems', len(value)):
            return False
        if any(not sub(schema.get('items', True), v) for v in value):
            return False
        if schema.get('uniqueItems') is True and any(
                _same(a, b) for i, a in enumerate(value) for b in value[:i]):
            return False
    if isinstance(value, str):
        if len(value) < schema.get('minLength', 0) or len(value) > schema.get('maxLength', len(value)):
            return False
        if 'pattern' in schema and not re.search(_ecma(schema['pattern']), value, re.ASCII):
            return False
    if type(value) in (int, float):
        if value < schema.get('minimum', value) or value > schema.get('maximum', value):
            return False
    return True


def validator(schema):
    """`raw -> bool` for *schema*; raises SchemaError now if it uses anything this
    checker does not implement."""
    _audit(schema)
    return lambda raw: _ok(schema, raw, schema, 0) is True
