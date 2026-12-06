"""T-151 slice 2 (G6): a chat cancel and a chat resume ask with a card first (a
resume now asks whether or not it dispatches, A-PAUSE-1206). Nothing moves until
the card is confirmed by its own word (`cancel`, `resume`); a stop card keeps
`stop`. A confirmation whose mission changed since the card is refused. The API
and SPA controls stay direct."""

import pytest

from archeus.core import ports
from archeus.core.application import commands, queries
from archeus.core.application.conversation import Conversations, post_message
from archeus.core.domain import entities
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.infra.db import rows
from v1.integration.test_intent import brain, make  # noqa: F401  (fixture)

MS = commands.Missions(policy=ports.AllowAllPolicy())


def _conv():
    return Conversations(missions=MS)


def _say(r, text, conversation_id=None):
    posted = r.run(post_message, text=text, conversation_id=conversation_id)
    r.settle()
    return posted, r.read(queries.reply_to, posted['message_id'])


def _mission(r):
    return r.run(commands.create_mission, title='Ship it', objective='o',
                 project_id=None)['id']


def _set(r, mid, state=None, **fields):
    def go(tx, actor):
        m = tx.get(entities.Mission, mid).entity
        if state is not None:
            tx.execute('UPDATE missions SET state = ? WHERE id = ?', (state, mid))
            tx.append(new_event('mission.state_changed', Ref('mission', mid), actor,
                                payload={'from': m.state, 'to': state},
                                workspace=m.workspace_id, project=m.project_id))
        if fields:
            tx.update(entities.Mission, mid, fields, actor=actor)
            tx.append(new_event('mission.updated', Ref('mission', mid), actor,
                                payload={'fields': sorted(fields)},
                                workspace=m.workspace_id, project=m.project_id))
    r.run(go)


def _state(r, mid):
    return r.read(lambda c: rows.get(c, entities.Mission, mid).entity.state)


def _confirm(r, card_message, text, conversation_id):
    return r.run(_conv().confirm_by_message, text=text, conversation_id=conversation_id,
                 message_id=card_message)


def _card_types(reply):
    return [c['type'] for c in reply['cards']]


def test_chat_cancel_asks_with_a_card_and_changes_nothing(make):
    r = make([brain()])
    mid = _mission(r)
    _, reply = _say(r, 'cancel Ship it')
    assert _card_types(reply) == ['cancel']
    assert _state(r, mid) == 'CREATED'


def test_cancel_card_confirmed_by_cancel_word_cancels_once(make):
    r = make([brain()])
    mid = _mission(r)
    posted, reply = _say(r, 'cancel Ship it')
    _confirm(r, reply['id'], 'cancel', posted['conversation_id'])
    assert _state(r, mid) == 'CANCELLED'
    with pytest.raises(ValueError):
        _confirm(r, reply['id'], 'cancel', posted['conversation_id'])


def test_cancel_word_refuses_a_stop_card_and_stop_refuses_a_cancel_card(make):
    r = make([brain()])
    mid = _mission(r)
    _set(r, mid, state='EXECUTING')
    posted, stop = _say(r, 'stop Ship it')
    assert _card_types(stop) == ['stop']
    with pytest.raises(ValueError):
        _confirm(r, stop['id'], 'cancel', posted['conversation_id'])
    _set(r, mid, state='CREATED')
    posted, cancel = _say(r, 'cancel Ship it')
    with pytest.raises(ValueError):
        _confirm(r, cancel['id'], 'stop', posted['conversation_id'])
    assert _state(r, mid) == 'CREATED'


def test_chat_resume_that_dispatches_asks_first(make):
    r = make([brain()])
    mid = _mission(r)
    _set(r, mid, state='PAUSED', held_from='EXECUTING')
    _, reply = _say(r, 'resume Ship it')
    assert _card_types(reply) == ['resume']
    assert _state(r, mid) == 'PAUSED'


def test_chat_resume_before_plan_asks_too(make):
    r = make([brain()])
    mid = _mission(r)
    _set(r, mid, state='PAUSED', held_from='PLANNING')
    _, reply = _say(r, 'resume Ship it')
    assert _card_types(reply) == ['resume']
    assert _state(r, mid) == 'PAUSED'


def test_stale_cancel_card_is_refused(make):
    r = make([brain()])
    mid = _mission(r)
    posted, reply = _say(r, 'cancel Ship it')
    assert _card_types(reply) == ['cancel']
    _set(r, mid, objective='changed since the card')
    with pytest.raises(ValueError):
        _confirm(r, reply['id'], 'cancel', posted['conversation_id'])
    assert _state(r, mid) == 'CREATED'


def test_api_cancel_and_resume_stay_direct(make):
    r = make([brain()])
    mid = _mission(r)
    r.run(lambda tx, actor: MS.cancel(tx, actor=actor, mission_id=mid))
    assert _state(r, mid) == 'CANCELLED'
    other = _mission(r)
    _set(r, other, state='PAUSED', held_from='EXECUTING')
    r.run(lambda tx, actor: MS.resume(tx, actor=actor, mission_id=other))
    assert _state(r, other) != 'PAUSED'
