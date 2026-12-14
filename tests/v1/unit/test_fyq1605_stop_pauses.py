"""FYQ1605 (owner Q332, 2026-12-14, option a): a confirmed `stop` card on an EXECUTING
mission only pauses it (the work is kept, resumable). Dropping the work is the `cancel`
card, which needs the step-up PIN (Q139). A stop confirmation on a mission that cannot
pause is refused like a pause, and writes nothing."""

import pytest

from archeus.core import ports
from archeus.core.application import commands
from archeus.core.application.conversation import Conversations
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.infra.db import Database, rows
from archeus.infra.db.writer import InvalidTransition

ACTOR = Ref('user_device', ids.new_id('principal'))
TITLE = 'Keep the work'


@pytest.fixture
def db(archeus_home):
    d = Database.open()
    try:
        yield d
    finally:
        d.close()


def _convs():
    return Conversations(missions=commands.Missions(policy=ports.AllowAllPolicy()),
                         harnesses=lambda: ())


def _mission(db, state):
    m = entities.Mission(id=ids.new_id('mission'), workspace_id=ids.GLOBAL_WORKSPACE,
                         title=TITLE, objective='o', origin='api', state=state)

    def run(tx, **_):
        tx.insert(m, actor=ACTOR)
        tx.append(new_event('mission.created', Ref('mission', m.id), ACTOR,
                            payload={'title': TITLE}, workspace=ids.GLOBAL_WORKSPACE))
    db.writer.execute(run, {})
    return m.id


def _row(db, mid):
    with db.read() as c:
        return rows.get(c, entities.Mission, mid)


def _ask(db, mid, verb):
    """The reply a `verb` on the mission leaves: its card, nothing moved yet."""
    posted = db.writer.execute(lambda tx, **_: _post(tx), {})
    out = db.writer.execute(_convs().apply_control, {
        'actor': ACTOR, 'message_id': posted['message_id'], 'verb': verb,
        'target': {'kind': 'mission', 'id': mid}, 'arg': ''})
    with db.read() as c:
        return rows.get(c, entities.Message, out['reply_id']).entity


def _post(tx):
    from archeus.core.application.conversation import post_message
    return post_message(tx, actor=ACTOR, text='ask it')


def _confirm(db, reply, text):
    return db.writer.execute(_convs().confirm_by_message, {
        'actor': ACTOR, 'text': text, 'conversation_id': reply.conversation_id,
        'message_id': reply.id})


def test_a_confirmed_stop_on_an_executing_mission_pauses_it_and_keeps_the_work(db):
    mid = _mission(db, 'EXECUTING')
    before = _row(db, mid).version
    reply = _ask(db, mid, 'stop_running')
    out = _confirm(db, reply, 'stop')
    after = _row(db, mid)
    assert after.entity.state == 'PAUSED'
    assert after.version == before + 1                # one transition, one version move
    assert out['resolution'] == 'mission_updated'


def test_the_stop_reply_says_stopped_that_the_work_is_kept_and_the_state_it_reached(db):
    mid = _mission(db, 'EXECUTING')
    reply = _ask(db, mid, 'stop_running')
    out = _confirm(db, reply, 'stop')
    with db.read() as c:
        said = rows.get(c, entities.Message, out['reply_id']).entity.text
    assert said.startswith('Stopped "%s": EXECUTING -> PAUSED.' % TITLE), said
    assert 'The work is kept' in said and 'resume' in said, said


def test_a_cancel_confirmation_still_ends_the_mission_cancelled(db):
    mid = _mission(db, 'PAUSED')                     # a running mission has no cancel edge
    reply = _ask(db, mid, 'cancel')
    assert [c['type'] for c in reply.cards] == ['cancel']
    _confirm(db, reply, 'cancel')
    assert _row(db, mid).entity.state == 'CANCELLED'


def test_a_stop_card_on_a_mission_that_cannot_pause_is_refused_and_writes_nothing(db):
    mid = _mission(db, 'PAUSED')
    reply = _ask(db, mid, 'stop_running')            # a card may exist from before the pause
    before = _row(db, mid)
    with pytest.raises(InvalidTransition):
        _confirm(db, reply, 'stop')
    after = _row(db, mid)
    assert (after.entity.state, after.version) == (before.entity.state, before.version)
    assert after.entity.state == 'PAUSED'
