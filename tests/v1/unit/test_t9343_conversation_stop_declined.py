"""T-3258, corrected: `Conversations.confirm_by_message` on a stale `stop` card
(a mission that can no longer be cancelled) raises `lifecycle.IllegalTrigger`
and writes nothing. The route answers 422 (archeus/api/server.py `_translate`)
and the writer's rollback drops the turn: the docstring's "a mission that can no
longer take the action writes nothing", pinned end to end by
tests/v1/integration/test_chat_verbs.py. The patch that declined with a reply
was reverted; whether a stale card should answer 200 declined is owner question
Q40.

The state machine is live in this rig: the real `commands.Missions` under
`AllowAllPolicy` on the real SQLite database (`FakeMissions` never raises).
Probes 4 and 5 pin the paths that must keep working: EXECUTING pauses then
cancels, PAUSED cancels without pausing.
"""

import pytest

from archeus.core import ports
from archeus.core.application import commands, lifecycle
from archeus.core.application.conversation import Conversations, post_message
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.infra.db import Database, rows

ACTOR = Ref('user_device', ids.new_id('principal'))
TITLE = 'Ship the report'


@pytest.fixture
def db():
    d = Database.open()
    try:
        yield d
    finally:
        d.close()


def _convs():
    """The real command object — the state machine is live in this rig."""
    return Conversations(missions=commands.Missions(policy=ports.AllowAllPolicy()),
                         harnesses=lambda: ())


def _mission_in(db, state=None):
    m = entities.Mission(id=ids.new_id('mission'), workspace_id=ids.GLOBAL_WORKSPACE,
                         title=TITLE, objective='o', origin='api', state=state)

    def run(tx, **_):
        tx.insert(m, actor=ACTOR)
        tx.append(new_event('mission.created', Ref('mission', m.id), ACTOR,
                            payload={'title': TITLE}, workspace=ids.GLOBAL_WORKSPACE))
    db.writer.execute(run, {})
    return m.id


def _stop_card_rig(db, state):
    """Seed a mission in *state*, open the primary conversation with a user
    turn, and post the Archeus message whose `stop` card names that mission
    (the shape a `stop_running` reply leaves). -> (mission_id, conversation_id,
    card message id)."""
    mid = _mission_in(db, state=state)
    version = _row(db, entities.Mission, mid).version
    posted = db.writer.execute(
        lambda tx, **_: post_message(tx, actor=ACTOR, text='stop it?'), {})
    card = entities.Message(id=ids.new_id('message'),
                            conversation_id=posted['conversation_id'], author='archeus',
                            text='Stopping "%s" pauses it, then cancels it. Confirm it '
                                 'on the card.' % TITLE,
                            cards=[{'type': 'stop', 'ref': {'kind': 'mission', 'id': mid},
                                    'based_on': version}])

    def run(tx, **_):
        tx.insert(card, actor=ACTOR)
        tx.append(new_event('message.created', Ref('message', card.id), ACTOR, payload={
            'author': 'archeus', 'conversation_id': posted['conversation_id'],
            'in_reply_to': None,
            'cards': [dict(c) for c in card.cards]}, workspace=ids.GLOBAL_WORKSPACE))
    db.writer.execute(run, {})
    return mid, posted['conversation_id'], card.id


def _confirm(db, conversation_id, card_id):
    return db.writer.execute(_convs().confirm_by_message,
                             dict(actor=ACTOR, text='stop',
                                  conversation_id=conversation_id,
                                  message_id=card_id))


def _row(db, cls, entity_id):
    with db.read() as c:
        return rows.get(c, cls, entity_id)


def _event_count(db, subject_id, etype=None):
    sql = 'SELECT COUNT(*) FROM events WHERE subject_id = ?'
    params = [subject_id]
    if etype is not None:
        sql += ' AND type = ?'
        params.append(etype)
    with db.read() as c:
        return c.execute(sql, tuple(params)).fetchone()[0]


# ── probes 1-3: the stale stop card raises and the turn is not written ─────

def _all_events(db):
    with db.read() as c:
        return c.execute('SELECT COUNT(*) FROM events').fetchone()[0]


def test_a_stop_card_on_a_finished_mission_raises(db):
    mid, cid, card_id = _stop_card_rig(db, 'COMPLETED')
    with pytest.raises(lifecycle.IllegalTrigger):
        _confirm(db, cid, card_id)
    assert _row(db, entities.Mission, mid).entity.state == 'COMPLETED'


def test_a_refused_stop_writes_no_message_intent_or_reply(db):
    _, cid, card_id = _stop_card_rig(db, 'COMPLETED')
    before = _all_events(db)
    with pytest.raises(lifecycle.IllegalTrigger):
        _confirm(db, cid, card_id)
    assert _all_events(db) == before


def test_a_refused_stop_does_not_move_the_mission_or_write_a_control_event(db):
    mid, cid, card_id = _stop_card_rig(db, 'COMPLETED')
    before_version = _row(db, entities.Mission, mid).version
    before_events = _event_count(db, mid)
    with pytest.raises(lifecycle.IllegalTrigger):
        _confirm(db, cid, card_id)
    row = _row(db, entities.Mission, mid)
    assert (row.entity.state, row.version) == ('COMPLETED', before_version)
    assert _event_count(db, mid) == before_events


# ── probes 4-5: the paths that work today keep working (GREEN today, pins) ───

def test_a_stop_card_on_an_executing_mission_still_pauses_then_cancels(db):
    """T-3258 probe 4, the anti-over-correction probe: the EXECUTING happy
    path stays end to end — pause, then cancel, one turn, `mission_updated`."""
    mid, cid, card_id = _stop_card_rig(db, 'EXECUTING')
    out = _confirm(db, cid, card_id)
    assert out['resolution'] == 'mission_updated'
    assert _row(db, entities.Mission, mid).entity.state == 'CANCELLED'
    text = _row(db, entities.Message, out['reply_id']).entity.text
    assert text == 'Stopped "%s": EXECUTING -> CANCELLED.' % TITLE


def test_a_stop_card_on_a_paused_mission_still_cancels_without_pausing(db):
    """T-3258 probe 5: the cancel-only path from PAUSED still lands CANCELLED
    and never asks for pause — exactly one `mission.state_changed` event for
    the mission (a pause would be a second one, and from PAUSED an illegal
    one), with the confirm's reason on the stored transition."""
    mid, cid, card_id = _stop_card_rig(db, 'PAUSED')
    out = _confirm(db, cid, card_id)
    assert out['resolution'] == 'mission_updated'
    assert _row(db, entities.Mission, mid).entity.state == 'CANCELLED'
    assert _event_count(db, mid, 'mission.state_changed') == 1   # the cancel alone
    with db.read() as c:
        ev = c.execute("SELECT payload FROM events WHERE subject_id = ? AND type = "
                       "'mission.state_changed'", (mid,)).fetchone()
    assert 'stop: confirmed in message' in (ev[0] or '')
