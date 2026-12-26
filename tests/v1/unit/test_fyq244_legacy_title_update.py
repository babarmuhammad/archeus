"""fyq244 probe: a mission row stored with a title over its write cap loads whole (owner
Q148), so an update that leaves the title alone must still go through. Tx.update rebuilds
the entity outside rows.decode, where the write-cap check is on, so today it refuses."""

import json

from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.infra.db import Database

WS = ids.GLOBAL_WORKSPACE


def test_an_objective_update_of_a_mission_stored_with_a_long_title_goes_through(tmp_path):
    db = Database.open(str(tmp_path / 'fyq244.db'))
    try:
        mid = ids.new_id('mission')
        actor = Ref('user_device', ids.new_id('principal'))
        def insert_mission(tx, **_):
            tx.insert(entities.Mission(id=mid, workspace_id=WS, title='t', objective='o'), actor=actor)
            tx.append(new_event('mission.updated', Ref('mission', mid), actor, payload={},
                                workspace=WS))

        db.writer.execute(insert_mission, {})

        def age_title(tx, **_):
            body = json.loads(tx.execute('SELECT body FROM missions WHERE id = ?', (mid,)).fetchone()[0])
            body['title'] = 'x' * 300
            tx.execute('UPDATE missions SET body = ? WHERE id = ?', (json.dumps(body), mid))

        db.writer.execute(age_title, {})
        def edit_objective(tx, **_):
            tx.update(entities.Mission, mid, {'objective': 'changed'}, actor=actor)
            tx.append(new_event('mission.updated', Ref('mission', mid), actor, payload={},
                                workspace=WS))

        db.writer.execute(edit_objective, {})
    finally:
        db.close()
