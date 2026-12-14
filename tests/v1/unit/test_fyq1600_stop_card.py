"""FYQ1600 (owner Q137, 2026-12-14, option a): a stop card carries the mission
version it was asked against, like the cancel, pause and resume cards, and a
stale stop confirmation is refused with "ask again". The TUI stop act is
offered only while the card is current; the TUI resume act is not offered for
a hold with no record of where it was held from (Core refuses it, commands.py
resume)."""

import pytest

from archeus.core import ports
from archeus.core.application import commands, lifecycle
from archeus.core.application.conversation import Conversations
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.infra.db import Database, rows
from archeus.cli._api import endpoints

from .test_gaps_cli_tui_screens import make_app, render, all_acts
from archeus.cli.tui import screens as SC

ACTOR = Ref('user_device', ids.new_id('principal'))
TITLE = 'Ship the report'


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


def _version(db, mid):
    with db.read() as c:
        return rows.get(c, entities.Mission, mid).version


def _row(db, mid):
    with db.read() as c:
        return rows.get(c, entities.Mission, mid)


def _stop_running(db, mid):
    """The reply a `stop` on an EXECUTING mission leaves: its one stop card."""
    posted = db.writer.execute(lambda tx, **_: _post(tx), {})
    out = db.writer.execute(_convs().apply_control, {
        'actor': ACTOR, 'message_id': posted['message_id'], 'verb': 'stop_running',
        'target': {'kind': 'mission', 'id': mid}, 'arg': ''})
    with db.read() as c:
        reply = rows.get(c, entities.Message, out['reply_id']).entity
    return out, reply


def _post(tx):
    from archeus.core.application.conversation import post_message
    return post_message(tx, actor=ACTOR, text='stop it')


def _confirm(db, reply, text='stop'):
    return db.writer.execute(_convs().confirm_by_message, {
        'actor': ACTOR, 'text': text, 'conversation_id': reply.conversation_id,
        'message_id': reply.id})


def test_a_stop_running_card_carries_the_mission_version_it_was_asked_against(db):
    mid = _mission(db, 'EXECUTING')
    _, reply = _stop_running(db, mid)
    (card,) = [c for c in reply.cards if c['type'] == 'stop']
    assert card['ref'] == {'kind': 'mission', 'id': mid}
    assert card['based_on'] == _version(db, mid)


def test_a_stop_card_confirmed_after_the_mission_changed_is_refused_and_writes_nothing(db):
    mid = _mission(db, 'EXECUTING')
    _, reply = _stop_running(db, mid)
    db.writer.execute(lambda tx, **_: commands.Missions(
        policy=ports.AllowAllPolicy()).pause(tx, actor=ACTOR, mission_id=mid,
                                             reason='moved after the card'), {})
    before = _row(db, mid)
    with pytest.raises(ValueError, match='changed since this card; ask again'):
        _confirm(db, reply)
    after = _row(db, mid)
    assert (after.entity.state, after.version) == (before.entity.state, before.version)
    assert after.entity.state == 'PAUSED'


def test_a_fresh_stop_card_still_pauses_then_cancels_the_executing_mission(db):
    mid = _mission(db, 'EXECUTING')
    _, reply = _stop_running(db, mid)
    out = _confirm(db, reply)
    assert out['resolution'] == 'mission_updated'
    assert _row(db, mid).entity.state == 'CANCELLED'


def _stop_card_app():
    return make_app({endpoints.get_mission('m1'): {'id': 'm1', 'state': 'EXECUTING',
                                                   'title': 'Old run', 'version': 2}})


def test_the_stop_act_is_not_offered_when_the_card_is_not_current():
    app, _ = _stop_card_app()
    doc = render(app, SC.card, {'id': 'msg1'}, 0,
                 {'ref': {'kind': 'mission', 'id': 'm1'}, 'type': 'stop', 'based_on': 1})
    assert all_acts(doc)[0]['disabled'] == 'This ask is not current.'


def test_the_stop_act_is_offered_when_the_card_is_current():
    app, _ = _stop_card_app()
    doc = render(app, SC.card, {'id': 'msg1'}, 0,
                 {'ref': {'kind': 'mission', 'id': 'm1'}, 'type': 'stop', 'based_on': 2})
    assert all_acts(doc)[0]['disabled'] is None


def test_the_resume_act_is_not_offered_for_a_hold_with_no_record_of_where_it_came_from():
    app, _ = make_app({endpoints.get_mission('m1'): {
        'id': 'm1', 'state': 'PAUSED', 'title': 'Held', 'version': 2, 'held_from': None}})
    doc = render(app, SC.card, {'id': 'msg1'}, 0,
                 {'ref': {'kind': 'mission', 'id': 'm1'}, 'type': 'resume', 'based_on': 2,
                  'says': 'resume it?'})
    assert all_acts(doc)[0]['disabled'] == \
        'This mission has no record of where it was held from.'


def test_the_resume_act_is_offered_for_a_hold_with_a_record():
    app, _ = make_app({endpoints.get_mission('m1'): {
        'id': 'm1', 'state': 'PAUSED', 'title': 'Held', 'version': 2,
        'held_from': 'EXECUTING'}})
    doc = render(app, SC.card, {'id': 'msg1'}, 0,
                 {'ref': {'kind': 'mission', 'id': 'm1'}, 'type': 'resume', 'based_on': 2,
                  'says': 'resume it?'})
    assert all_acts(doc)[0]['disabled'] is None
