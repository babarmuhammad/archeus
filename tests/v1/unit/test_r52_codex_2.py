"""Codex r52 finding 2: archeus/core/domain/entities.py:746 caps a mission title at 200
characters inside the shared entity check, and archeus/infra/db/rows.py decode()
runs that same check on stored rows. Missions written before the cap (bade086b,
r51) had no title cap at all, so an older 201-character title must still decode whole
(owner Q148: the cap applies to writes and title edits only). The write side is pinned.
"""

import json

import pytest

from archeus.core.domain import entities, ids
from archeus.infra.db import rows

WS = ids.new_id('workspace')
MIS = ids.new_id('mission')


def _stored_mission(title):
    data = entities.Mission(id=MIS, workspace_id=WS, title='t', objective='o').to_dict()
    data['title'] = title
    record = {'body': json.dumps(data, sort_keys=True), 'version': 1, 'created_at': None,
              'updated_at': None, 'created_by': None, 'updated_by': None}
    return record


def test_a_new_write_of_a_201_character_title_is_still_refused():
    with pytest.raises(ValueError):
        entities.Mission(id=MIS, workspace_id=WS, title='t' * 201, objective='o')


def test_a_stored_mission_with_an_older_201_character_title_still_decodes():
    row = rows.decode(entities.Mission, _stored_mission('T' * 201))
    assert row.entity.title == 'T' * 201
