"""fyq899 (owner answer A-PAUSE-1206): a chat pause and a chat resume ask with a
card before any effect, as a chat cancel does. Nothing moves until the card is
confirmed by its own word (`pause`, `resume`); a card whose mission changed
since is refused."""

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
    return r.run(Conversations(missions=MS).confirm_by_message, text=text,
                 conversation_id=conversation_id, message_id=card_message)


def _card_types(reply):
    return [c['type'] for c in reply['cards']]


def test_chat_pause_asks_with_a_card_and_changes_nothing(make):
    r = make([brain()])
    mid = _mission(r)
    _set(r, mid, state='EXECUTING')
    _, reply = _say(r, 'pause Ship it')
    assert _card_types(reply) == ['pause']
    assert _state(r, mid) == 'EXECUTING'


def test_pause_card_confirmed_by_pause_word_pauses(make):
    r = make([brain()])
    mid = _mission(r)
    _set(r, mid, state='EXECUTING')
    posted, reply = _say(r, 'pause Ship it')
    _confirm(r, reply['id'], 'pause', posted['conversation_id'])
    assert _state(r, mid) == 'PAUSED'


def test_stale_pause_card_is_refused(make):
    r = make([brain()])
    mid = _mission(r)
    _set(r, mid, state='EXECUTING')
    posted, reply = _say(r, 'pause Ship it')
    _set(r, mid, objective='changed since the card')
    with pytest.raises(ValueError):
        _confirm(r, reply['id'], 'pause', posted['conversation_id'])
    assert _state(r, mid) == 'EXECUTING'


def test_chat_resume_asks_with_a_card_and_changes_nothing(make):
    r = make([brain()])
    mid = _mission(r)
    _set(r, mid, state='PAUSED', held_from='EXECUTING')
    _, reply = _say(r, 'resume Ship it')
    assert _card_types(reply) == ['resume']
    assert _state(r, mid) == 'PAUSED'


def test_chat_resume_before_plan_asks_with_a_card_and_changes_nothing(make):
    r = make([brain()])
    mid = _mission(r)
    _set(r, mid, state='PAUSED', held_from='PLANNING')
    _, reply = _say(r, 'resume Ship it')
    assert _card_types(reply) == ['resume']
    assert _state(r, mid) == 'PAUSED'


def test_resume_card_confirmed_by_resume_word_resumes(make):
    r = make([brain()])
    mid = _mission(r)
    _set(r, mid, state='PAUSED', held_from='PLANNING')
    posted, reply = _say(r, 'resume Ship it')
    _confirm(r, reply['id'], 'resume', posted['conversation_id'])
    assert _state(r, mid) != 'PAUSED'


def test_stale_resume_card_is_refused(make):
    r = make([brain()])
    mid = _mission(r)
    _set(r, mid, state='PAUSED', held_from='EXECUTING')
    posted, reply = _say(r, 'resume Ship it')
    _set(r, mid, objective='changed since the card')
    with pytest.raises(ValueError):
        _confirm(r, reply['id'], 'resume', posted['conversation_id'])
    assert _state(r, mid) == 'PAUSED'


def test_chat_resume_on_a_blocked_mission_asks_and_changes_nothing(make):
    r = make([brain()])
    mid = _mission(r)
    _set(r, mid, state='BLOCKED', held_from='EXECUTING')
    _, reply = _say(r, 'resume Ship it')
    assert _card_types(reply) == ['resume']
    assert _state(r, mid) == 'BLOCKED'


def test_resume_card_on_a_blocked_mission_takes_it_out_of_blocked(make):
    r = make([brain()])
    mid = _mission(r)
    _set(r, mid, state='BLOCKED', held_from='EXECUTING')
    posted, reply = _say(r, 'resume Ship it')
    _confirm(r, reply['id'], 'resume', posted['conversation_id'])
    # BLOCKED -unblock-> RESUMED -redispatch-> EXECUTING (held_from EXECUTING is in force)
    assert _state(r, mid) == 'EXECUTING'


def test_stale_resume_card_on_a_blocked_mission_is_refused(make):
    r = make([brain()])
    mid = _mission(r)
    _set(r, mid, state='BLOCKED', held_from='EXECUTING')
    posted, reply = _say(r, 'resume Ship it')
    _set(r, mid, objective='changed since the card')
    with pytest.raises(ValueError):
        _confirm(r, reply['id'], 'resume', posted['conversation_id'])
    assert _state(r, mid) == 'BLOCKED'
