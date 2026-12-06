"""Owner answers 105 and 106 (round 53): a relation end must name its own kind, and the
security-bearing entities refuse a wrong-typed field on a new write and on a stored row.
Item 109 is pinned in test_fyq750_mission_criteria_read.py; 107 and 108 in their own files."""

import dataclasses
import json

import pytest

from archeus.core.domain import entities as E, ids
from archeus.infra.db import rows

MISSION = ids.new_id('mission')
TASK = ids.new_id('task')


def _record(body):
    return {'body': json.dumps(body), 'version': 1, 'created_at': None, 'updated_at': None,
            'created_by': 'p', 'updated_by': 'p'}


def _relation(**over):
    base = dict(id=ids.new_id('relation'), src_kind='mission', src_id=MISSION, rel='contradicts',
                dst_kind='mission', dst_id=ids.new_id('mission'))
    return E.Relation(**dict(base, **over))


@pytest.mark.parametrize('ends', [
    dict(src_kind='mission', src_id=TASK),
    dict(dst_kind='mission', dst_id=TASK),
    dict(src_kind='task', src_id=MISSION),
])
def test_a_new_relation_end_of_another_kind_is_refused(ends):
    with pytest.raises(ValueError, match='another kind'):
        _relation(**ends)


def test_a_stored_mixed_kind_relation_end_still_loads():
    body = dict(dataclasses.asdict(_relation()), src_id=TASK)
    assert rows.decode(E.Relation, _record(body)).entity.src_id == TASK


_TYPED_FIELDS = [(cls, field) for cls in (E.Plan, E.Execution, E.PolicyRule, E.Approval)
                 for field in cls._TYPED]
_WRONG = {'str': 5, 'int': 'x', 'bool': 'x', 'dict': 'x', 'list': 'x'}


@pytest.mark.parametrize('cls, field', _TYPED_FIELDS)
def test_a_wrong_typed_security_field_is_refused(cls, field):
    with pytest.raises(ValueError, match=field):
        cls.refuse_wrong_types({field: _WRONG[cls._TYPED[field]]})


@pytest.mark.parametrize('kwargs', [
    dict(kind=5, scopes=()),
    dict(kind='user_device', scopes=5),
])
def test_a_principal_with_wrong_typed_fields_is_refused(kwargs):
    with pytest.raises(ValueError):
        E.Principal(id=ids.new_id('principal'), **kwargs)


@pytest.mark.parametrize('field, bad', [
    ('principal_id', 5), ('origin', 5), ('client_type', 5), ('supersede', True), ('pin_hash', 5),
])
def test_a_device_with_wrong_typed_fields_is_refused(field, bad):
    good = dict(id=ids.new_id('device'), principal_id=ids.new_id('principal'), name='n',
                platform='desktop')
    with pytest.raises(ValueError):
        E.Device(**dict(good, **{field: bad}))
