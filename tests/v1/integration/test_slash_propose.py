"""The PROPOSE slash commands over a real Core (P28 S6, T-153 section 3): `/stop`,
`/pause`, `/resume` (alias `/rigioca`) and `/cancel` post the plain-text verb. The
slash form and the plain form ask the same card, and nothing moves until that card
is confirmed. `//stop` is plain text."""

import pytest

from archeus.core.application import queries
from archeus.core.application.conversation import post_message
from archeus.core.domain import entities
from archeus.infra.db import rows
from v1.integration.test_intent import brain, make  # noqa: F401  (fixture)
from v1.integration.test_t151_cancel_resume import (_card_types, _mission, _say, _set,
                                                    _state)

CASES = [
    ('/stop Ship it', 'stop Ship it', 'EXECUTING', None, 'stop'),
    ('/pause Ship it', 'pause Ship it', 'EXECUTING', None, 'pause'),
    ('/cancel Ship it', 'cancel Ship it', 'CREATED', None, 'cancel'),
    ('/rigioca Ship it', 'resume Ship it', 'PAUSED', 'EXECUTING', 'resume'),
]


def _recorded(r):
    return r.read(lambda c: sorted(i.entity.utterance for i in rows.where(c, entities.Intent)))


@pytest.mark.parametrize('slash_text, plain, state, held, card', CASES)
def test_the_slash_form_asks_the_card_the_plain_verb_asks_and_moves_nothing(
        make, slash_text, plain, state, held, card):
    r = make([brain()])
    mid = _mission(r)
    _set(r, mid, state=state, **({'held_from': held} if held else {}))
    _, slashed = _say(r, slash_text)
    assert _card_types(slashed) == [card]
    assert _state(r, mid) == state
    assert plain in _recorded(r)                     # recorded like the plain verb
    _, plained = _say(r, plain)
    assert (slashed['cards'], slashed['text']) == (plained['cards'], plained['text'])
    assert _state(r, mid) == state


@pytest.mark.parametrize('text', ['/cancel', '/stop', '/pause', '/rigioca', '/stop Nobody'])
def test_a_command_without_a_mission_it_can_name_is_refused_and_nothing_is_recorded(make, text):
    r = make([brain()])
    with pytest.raises(ValueError, match='Nothing sent'):
        r.run(post_message, text=text)
    assert r.read(lambda c: list(rows.where(c, entities.Message))) == []


def test_a_double_slash_stop_is_plain_text_and_asks_no_card(make):
    r = make([brain()])
    mid = _mission(r)
    _set(r, mid, state='EXECUTING')
    posted = r.run(post_message, text='//stop Ship it')
    r.settle()
    assert r.read(lambda c: rows.get(c, entities.Message, posted['message_id']).entity.text) \
        == '/stop Ship it'
    assert r.read(queries.reply_to, posted['message_id']) is None or \
        'stop' not in _card_types(r.read(queries.reply_to, posted['message_id']))
    assert _state(r, mid) == 'EXECUTING'
