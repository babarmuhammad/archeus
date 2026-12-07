"""T-3258: `Conversations.confirm_by_message` must decline a stale `stop` card,
not raise. A click on the stop card the system itself displayed, on a mission
that can no longer be cancelled (the ordinary case of a card left on screen
while the mission finished), escapes `lifecycle.IllegalTrigger` out of the
whole turn: the unguarded pause/cancel pair in `confirm_by_message`
(archeus/core/application/conversation.py:294-321) calls `Missions.cancel`,
which goes through `Missions._by_state`
(archeus/core/application/commands.py:568-573) and raises when no edge from
the current state leads to CANCELLED. Because the post and the intent are in
the same transaction, the raise rolls back the user's message, its
`control_verb` intent and the reply — the opposite of the docstring's promise
("a mission that can no longer be cancelled writes nothing"), while the
sibling path `_mission_verb` (archeus/core/application/conversation.py:323-336)
already catches the same exception pair and answers `declined`.

THE STATE MACHINE IS LIVE IN THIS RIG: the real `commands.Missions` under
`AllowAllPolicy` on the real SQLite database, so `cancel` really consults
`states.py` and really raises (`FakeMissions`, as used in
tests/v1/unit/test_gaps_core_application_conversation.py, cannot express the
defect: its `cancel` never consults the machine). The rig is copied, not
imported across files, from tests/v1/unit/test_gaps27_core_lifecycle_grammar_b.py
(Database.open/_write/ACTOR) and
tests/v1/unit/test_gaps27_app_commands_outcomes_work_a.py (`_mission_in`);
the stop-card shape from tests/v1/unit/test_gaps_core_application_conversation.py:567-572.

Probes 1-3 are RED today (the trigger escapes the writer and rolls the turn
back); probe 4 and probe 5 pin the paths that must keep working: EXECUTING
still pauses then cancels, PAUSED still cancels without pausing.
"""

import pytest

from archeus.core import ports
from archeus.core.application import commands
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
    posted = db.writer.execute(
        lambda tx, **_: post_message(tx, actor=ACTOR, text='stop it?'), {})
    card = entities.Message(id=ids.new_id('message'),
                            conversation_id=posted['conversation_id'], author='archeus',
                            text='Stopping "%s" pauses it, then cancels it. Confirm it '
                                 'on the card.' % TITLE,
                            cards=[{'type': 'stop', 'ref': {'kind': 'mission', 'id': mid}}])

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


# ── probes 1-3: the stale stop card is declined, the turn is kept, the mission
#    is untouched (RED today: IllegalTrigger escapes the writer) ───────────────

def test_a_stop_card_on_a_finished_mission_is_declined_not_raised(db):
    """T-3258 probe 1. A `stop` card on a COMPLETED mission (no cancel edge
    from COMPLETED in states.py) must return the `declined` resolution with
    the sibling's words, not raise from inside the write transaction."""
    mid, cid, card_id = _stop_card_rig(db, 'COMPLETED')
    out = _confirm(db, cid, card_id)
    assert out['resolution'] == 'declined'
    text = _row(db, entities.Message, out['reply_id']).entity.text
    assert TITLE in text                                        # names the mission
    assert 'COMPLETED' in text                                  # and its state
    assert 'cannot stop' in text                                # the decline's words
    assert _row(db, entities.Mission, mid).entity.state == 'COMPLETED'


def test_the_message_that_asked_is_kept_when_the_stop_is_declined(db):
    """T-3258 probe 2. Today the raise rolls all three rows back, so this
    probe fails on the missing rows before it fails on the exception. The
    honest reading of the docstring: the turn (message, intent, reply) is
    kept, the mission is untouched."""
    mid, cid, card_id = _stop_card_rig(db, 'COMPLETED')
    out = _confirm(db, cid, card_id)
    with db.read() as c:
        posted = rows.get(c, entities.Message, out['message_id'])
        reply = rows.get(c, entities.Message, out['reply_id'])
        intent = rows.get(c, entities.Intent, out['intent_id'])
    assert posted is not None and posted.entity.author == 'user'
    assert posted.entity.text == 'stop'
    assert reply is not None and reply.entity.author == 'archeus'
    assert 'cannot stop' in reply.entity.text
    assert intent is not None and intent.entity.kind == 'control_verb'
    assert intent.entity.resolution == 'declined'
    assert intent.entity.message_id == out['message_id']


def test_declining_a_stop_does_not_move_the_mission_or_write_a_control_event(db):
    """T-3258 probe 3, the transaction-boundary probe: the mission row's
    version and its event count are unchanged after the decline. Guards
    against a fix that swallows the exception after `pause` already fired —
    the pause/cancel pair must never be half-applied."""
    mid, cid, card_id = _stop_card_rig(db, 'COMPLETED')
    before_version = _row(db, entities.Mission, mid).version
    before_events = _event_count(db, mid)
    out = _confirm(db, cid, card_id)
    assert out['resolution'] == 'declined'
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
