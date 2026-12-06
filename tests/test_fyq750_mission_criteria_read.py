"""Mission.success_criteria: a falsy non-list stored value on read (owner decision pin).

Finding fyq750 #415-2. The write path refuses a falsy non-list criteria value, and the read path
(rows.decode) refuses it the same way. Q109 asks for read coercion to no criteria instead.
That loosens the read of a corrupt row, so the choice is for the owner: the strict xfail below
records the open item, and the non-xfail pins hold the current write refusal and the read
refusal of a truthy value.
"""
import json

import pytest

from archeus.core.domain import entities as E, ids
from archeus.infra.db import rows

WS = ids.GLOBAL_WORKSPACE
FALSY = [0, None, '', {}, False]


def _mission(**kw):
    return E.Mission(id=kw.pop('id', ids.new_id('mission')), workspace_id=WS, title='T',
                     objective='O', **kw)


def _record(stored):
    m = _mission(success_criteria=(
        {'text': 'done', 'check': 'automatic', 'origin': 'explicit'},))
    data = m.to_dict()
    data['success_criteria'] = stored
    return {'body': json.dumps(data), 'version': 1, 'created_at': None, 'updated_at': None,
            'created_by': 'user_x', 'updated_by': 'user_x'}


@pytest.mark.parametrize('value', FALSY)
def test_a_falsy_non_list_criteria_is_refused_on_write(value):
    with pytest.raises(ValueError, match='is not a list'):
        _mission(success_criteria=value)


def test_a_truthy_garbage_criteria_is_refused_on_read():
    with pytest.raises(ValueError, match='is not a list'):
        rows.decode(E.Mission, _record(5))


def test_a_stored_list_of_criteria_loads_as_a_tuple():
    got = rows.decode(E.Mission, _record([{'text': 'done', 'check': 'automatic',
                                           'origin': 'explicit'}]))
    assert got.entity.success_criteria == ({'text': 'done', 'check': 'automatic',
                                            'origin': 'explicit'},)


@pytest.mark.parametrize('value', FALSY)
@pytest.mark.xfail(strict=True, reason='OWNER: Q109 read coercion of a falsy non-list criteria to '
                   '() is not implemented; entities.py:126-133 leaves it, so decode refuses it')
def test_a_falsy_non_list_criteria_loads_as_no_criteria(value):
    assert rows.decode(E.Mission, _record(value)).entity.success_criteria == ()
