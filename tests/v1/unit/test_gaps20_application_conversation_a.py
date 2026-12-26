"""T-1645: gap probes for archeus/core/application/conversation.py mission verbs and the
reprioritise reply (313-380). Runs on a real archeus.db under the test's own
ARCHEUS_HOME, through the writer, so the store and the entity rules are the real ones.

PREMISE (conversation.py:345-346): `int(arg)` sits in a try that catches only
lifecycle.IllegalTrigger. grammar.py:36 admits any digit run. A priority past signed
64-bit is refused by commands.reprioritise (T-2172), and conversation.py catches the
ValueError, so an oversized digit run is declined, not stored or raised.

Already pinned by test_gaps_core_application_conversation.py (not repeated here): the
decline sentences for gated, invalid and harness_down.
"""

import pytest

from archeus.core import ports
from archeus.core.application import commands, lifecycle
from archeus.core.application.conversation import Conversations, post_message
from archeus.core.domain import entities, ids
from archeus.core.domain.values import Ref
from archeus.infra.db import Database


@pytest.fixture
def db(archeus_home):
    d = Database.open()
    yield d
    d.close()


@pytest.fixture
def actor():
    return Ref('user_device', ids.new_id('principal'))


def convs():
    return Conversations(missions=commands.Missions(policy=ports.AllowAllPolicy()),
                         harnesses=lambda: ())


def _scene(tx, *, actor, body):
    return body(tx, actor)


def _run(db, actor, body):
    return db.writer.execute(_scene, {'actor': actor, 'body': body})


def _mission(db, actor, title):
    return db.writer.execute(commands.create_mission,
                             {'actor': actor, 'title': title, 'objective': 'o'})['id']


def _cancel(db, actor, mid):
    return _run(db, actor, lambda tx, a: commands.Missions(
        policy=ports.AllowAllPolicy()).cancel(tx, actor=a, mission_id=mid))


def _msg(tx, actor, text):
    posted = post_message(tx, actor=actor, text=text)
    return tx.get(entities.Message, posted['message_id']).entity


def test_mission_verb_declines_on_illegal_trigger_and_names_both_states(db, actor):
    mid = _mission(db, actor, 'Alpha')

    def ok(tx, a):
        return convs()._mission_verb(tx, a, 'cancel', mid, _msg(tx, a, 'cancel Alpha'))

    text, resolution = _run(db, actor, ok)
    assert (text, resolution) == ('Cancel "Alpha"? A cancelled mission does not come back. '
                                  'Confirm it on the card.', 'answered')
    _cancel(db, actor, mid)

    def again(tx, a):
        return convs()._mission_verb(tx, a, 'cancel', mid, _msg(tx, a, 'cancel Alpha'))

    text, resolution = _run(db, actor, again)
    assert resolution == 'declined'
    assert text.startswith('I cannot cancel "Alpha": it is CANCELLED (')
    assert text.endswith(').')


def test_all_verb_answers_when_nothing_moved(db, actor):
    def pause(tx, a):
        return convs()._all_verb(tx, a, 'pause_all', _msg(tx, a, 'pause all'))

    text, resolution, moved = _run(db, actor, pause)
    assert (text, resolution, moved) == ('Nothing is running: nothing was paused.',
                                         'answered', [])

    def resume(tx, a):
        return convs()._all_verb(tx, a, 'resume_all', _msg(tx, a, 'resume all'))

    text, resolution, moved = _run(db, actor, resume)
    assert (text, resolution, moved) == ('Nothing the last Pause all paused is still paused.',
                                         'answered', [])


def test_reprioritise_four_outcomes(db, actor):
    live = _mission(db, actor, 'Alpha')
    ended = _mission(db, actor, 'Beta')
    _cancel(db, actor, ended)

    def call(mid, arg):
        def body(tx, a):
            return convs()._reprioritise(tx, a, mid, arg, _msg(tx, a, 'reprioritise'))
        return tuple(_run(db, actor, body))

    assert call(live, '') == (
        'Say the new priority for "Alpha" as a number, higher first (now 0): '
        '"reprioritise Alpha to 5".', 'declined')

    text, resolution = call(ended, '3')
    assert resolution == 'declined'
    assert text.startswith('I cannot reprioritise "Beta": ')
    assert text.endswith('.')

    assert call(live, '0') == ('"Alpha" already has priority 0.', 'answered')

    assert call(live, '7') == ('Priority of "Alpha": 0 -> 7 (dispatch order only).',
                               'mission_updated')


def test_reprioritise_huge_digit_run_is_declined(db, actor):
    """A 25-digit priority is past signed 64-bit: declined, and the row is untouched."""
    mid = _mission(db, actor, 'Gamma')
    big = '9' * 25

    def body(tx, a):
        return convs()._reprioritise(tx, a, mid, big, _msg(tx, a, 'reprioritise'))

    text, resolution = _run(db, actor, body)
    assert resolution == 'declined'
    assert text.startswith('I cannot reprioritise "Gamma": ')
    assert _run(db, actor, lambda tx, a: tx.get(entities.Mission, mid).entity.priority) == 0


@pytest.mark.parametrize('state, text', [
    ('unavailable', 'no harness that can make the call is installed'),
])
def test_decline_known_state_gives_its_sentence(db, actor, state, text):
    def body(tx, a):
        posted = post_message(tx, actor=a, text='what now?')
        out = convs().decline(tx, actor=a, message_id=posted['message_id'],
                              route_decision_id=None, state=state)
        return out['resolution'], [r.entity.text for r in tx.where(entities.Message)]

    resolution, texts = _run(db, actor, body)
    assert resolution == 'declined'
    assert any(text in t for t in texts)
