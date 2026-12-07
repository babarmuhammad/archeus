"""Owner round 52, Q185: the schedule pass reads the due automations through the listing
rules, so an unreadable automation row is logged by id and skipped and the other schedules
still fire. Today one undecodable row raises out of the due read and ends the pass.
"""

import logging

from archeus.core.application import automations as A
from archeus.core.domain import entities, ids
from v1.unit.test_r52_decision_pins_1 import _store, db  # noqa: F401  (fixture)

NOW = '2026-11-14T12:00:00.000Z'
PAST = '2026-11-14T11:00:00.000Z'


def test_q185_an_unreadable_schedule_row_is_skipped_and_the_others_fire(db, caplog):
    trigger = {'kind': 'schedule', 'type': 'mission.created', 'every': '1h'}
    good = entities.Automation(id=ids.new_id('automation'), workspace_id='ws_global',
                               name='good', trigger=trigger, next_run_at=PAST, state='ENABLED')
    bad = entities.Automation(id=ids.new_id('automation'), workspace_id='ws_global',
                              name='bad', trigger=trigger, next_run_at=PAST, state='ENABLED')
    # state stays ENABLED so the row is read: enabled() filters state in SQL since 047169a4
    # (merge 93a3fd0e), so a non-ENABLED bad row is never decoded or logged
    _store(db, (good, {}), (bad, {'body': '{'}))
    with db.read() as conn, caplog.at_level(logging.WARNING, logger='archeus.core'):
        due = A.due(conn, NOW)
    assert [a.id for a in due] == [good.id]
    assert bad.id in caplog.text
