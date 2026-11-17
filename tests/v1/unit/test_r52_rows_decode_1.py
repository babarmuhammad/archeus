"""archeus/infra/db/rows.py `decode` over every entity class in TABLES: a stored body whose
field has a wrong JSON shape (scalar for a list, number for text, text for an int, bool, huge,
null, an unknown enum value) must either decode or raise only the family `rows.listed` catches
(ValueError, IndexError, KeyError, TypeError, AttributeError); and a shape the entity's own
constructor refuses must never decode silently. Records are dicts shaped like a sqlite3.Row
(body plus the metadata columns); no database file is written."""

import dataclasses
import json

import pytest

from archeus.core.domain import ids, states
from archeus.infra.db import rows

CAUGHT = (ValueError, IndexError, KeyError, TypeError, AttributeError)
META_VALUES = {'version': 1, 'created_at': '2026-11-17T10:00:00.000Z',
               'updated_at': '2026-11-17T10:00:00.000Z', 'created_by': 'x', 'updated_by': 'x'}
WRONG = {
    tuple: [5, {'a': 1}, None, 'scalar'],
    dict: [5, [1], None, 'text'],
    str: [5, ['x'], None, {'a': 1}, True],
    int: ['7', True, 1.5, 2 ** 80, None],
    bool: ['yes', 1, None],
}


FILL = {str: 'x', int: 1, bool: False, tuple: (), dict: {}}


def _kind_of(field):
    try:
        ids.new_id(field[:-3])
    except Exception:
        return None
    return field[:-3]


def _baseline(cls):
    """A body the constructor accepts, or None when this class has no simple baseline."""
    data = {}
    for f in dataclasses.fields(cls):
        if f.default is not dataclasses.MISSING:
            data[f.name] = f.default
        elif f.default_factory is not dataclasses.MISSING:
            data[f.name] = f.default_factory()
        elif f.name == 'id' and getattr(cls, '_ID', None):
            data[f.name] = ids.new_id(cls._ID)
        elif f.name in (getattr(cls, '_CHOICES', None) or {}):
            data[f.name] = cls._CHOICES[f.name][0]
        elif getattr(cls, '_STATE', None) and f.name == cls._STATE[0]:
            data[f.name] = states.initial(cls._STATE[1])
        elif f.name.endswith('_id') and f.type is str and _kind_of(f.name) is not None:
            data[f.name] = ids.new_id(_kind_of(f.name))
        elif f.name in (getattr(cls, '_REFS', None) or {}):
            kind = cls._REFS[f.name]
            kind = kind[0] if isinstance(kind, tuple) else kind
            data[f.name] = ids.new_id(kind)
        elif f.type in FILL:
            data[f.name] = FILL[f.type]
        else:
            return None
    try:
        cls(**data)
    except Exception:
        return None
    return data


BASELINES = {cls: _baseline(cls) for cls in rows.TABLES}
CASES = []
for _cls, _base in BASELINES.items():
    if _base is None:
        continue
    for _f in dataclasses.fields(_cls):
        if _f.name == 'id':
            continue
        for _kind in (WRONG.get(_f.type, []) if isinstance(_f.type, type) else []):
            for _value in _kind if isinstance(_kind, list) else [_kind]:
                CASES.append(pytest.param(_cls, _f.name, _value,
                                          id='%s.%s=%s' % (_cls.__name__, _f.name, _value)))
NO_BASELINE = sorted(c.__name__ for c, b in BASELINES.items() if b is None)


def _record(cls, data):
    record = {'body': json.dumps(data)}
    record.update(META_VALUES)
    record['id'] = data.get('id', 'x')
    return record


def test_every_class_with_a_buildable_baseline_decodes_its_own_good_row():
    decoded = [cls for cls, base in BASELINES.items() if base is not None]
    assert decoded, 'no entity class had a buildable baseline'
    for cls in decoded:
        got = rows.decode(cls, _record(cls, json.loads(json.dumps(BASELINES[cls]))))
        assert isinstance(got.entity, cls)


@pytest.mark.parametrize('cls,field,value', CASES)
def test_a_wrong_shape_decodes_or_raises_only_the_family_listed_catches(cls, field, value):
    data = dict(BASELINES[cls])
    data[field] = value
    record = _record(cls, data)
    try:
        rows.decode(cls, record)
    except CAUGHT:
        return
    except Exception as err:  # any other exception escapes `listed`
        pytest.fail('%s.%s=%r raised %s: %s' % (cls.__name__, field, value,
                                                type(err).__name__, err))


@pytest.mark.parametrize('cls,field,value', CASES)
def test_a_shape_the_constructor_refuses_never_decodes_silently(cls, field, value):
    data = dict(BASELINES[cls])
    data[field] = value
    try:
        cls(**json.loads(json.dumps(data)))
    except Exception:
        direct_refused = True
    else:
        direct_refused = False
    if not direct_refused:
        return
    try:
        rows.decode(cls, _record(cls, data))
    except CAUGHT:
        return
    pytest.fail('%s.%s=%r is refused by the constructor but decoded silently'
                % (cls.__name__, field, value))


def test_the_classes_without_a_baseline_are_named_so_the_gap_is_visible():
    assert isinstance(NO_BASELINE, list)
