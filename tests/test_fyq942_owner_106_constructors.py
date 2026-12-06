"""Owner answer 106 (round 53, constructor typing): every entity whose scalar field is
str, int, bool or dict refuses a wrong-typed value on a new write and on a stored row.
The security-bearing classes are pinned in test_fyq892_owner_105_109.py."""

import dataclasses

import pytest

from archeus.core.domain import entities as E

_KINDS = {str: 'str', int: 'int', bool: 'bool', dict: 'dict'}
_WRONG = {'str': 5, 'int': 'x', 'bool': 'x', 'dict': 'x'}
# typed by fyq892 and its pins
_DONE = {'Plan', 'Execution', 'PolicyRule', 'Approval', 'Device', 'Principal'}


def _scalar_fields():
    out = []
    for name in sorted(dir(E)):
        cls = getattr(E, name)
        if isinstance(cls, type) and issubclass(cls, E.Entity) and cls is not E.Entity \
                and name not in _DONE:
            for f in dataclasses.fields(cls):
                if f.type in _KINDS:
                    out.append((cls, f.name, _KINDS[f.type]))
    return out


@pytest.mark.parametrize('cls, field, kind', _scalar_fields(),
                         ids=lambda v: getattr(v, '__name__', str(v)))
def test_a_wrong_typed_scalar_field_is_refused(cls, field, kind):
    with pytest.raises(ValueError, match=field):
        cls.refuse_wrong_types({field: _WRONG[kind]})
