"""fyq1513b: a mission title that two live missions fold to is answered, not sent to the brain.

fyq1513 (owner Q202 A) made `grammar.ambiguous_missions` name the missions; nothing
called it, so `cancel Ship it` with two such titles still reached the model. Here the
intent worker (`archeus/core/missions/intent.py` `read`) asks for it only when `resolve`
returned None, and the conversation posts one plain reply naming each candidate by title
and id. No mission moves, no memory is saved, and the model is not called.

The rig is the unit-test rig of tests/v1/unit/test_gaps_core_missions_intent.py: the real
worker, outbox, grammar and conversation commands over a real temporary database, with the
model call faked. One of the two titles ends in a zero-width joiner (U+200D), which the
grammar key drops, so the two titles fold to one key.
"""

import pytest

from archeus.core.application import grammar
from archeus.core.domain import entities
from archeus.core.missions import intent as mi
from v1.unit.test_gaps_core_missions_intent import Rig, reading, ASKED

ZWJ = '‍'
CANCEL = 'cancel Ship it'


@pytest.fixture
def make(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude'))
    return lambda **kw: Rig(**kw)


def _states(r, *missions):
    return [r.one(entities.Mission, m.id).state for m in missions]


def test_a_title_pair_that_folds_to_one_key_is_answered_with_both_and_nothing_else(make):
    # read(): the grammar cannot obey either title, so the text is the brain's by default.
    # Here it must instead get one reply naming both missions, and nothing else happens.
    r = make()
    a = r.mission(title='Ship it')
    b = r.mission(title='Ship it' + ZWJ)
    memories_before = len(r.rows(entities.KnowledgeItem))
    posted = r.post(CANCEL)
    assert r.pass_once()['changed'] is True

    assert r.calls.specs == []                                 # no brain call
    assert _states(r, a, b) == ['CREATED', 'CREATED']          # no mission changed
    assert len(r.rows(entities.KnowledgeItem)) == memories_before   # no memory saved
    it = r.intent(posted['message_id'])
    assert (it.kind, it.via, it.resolution) == ('control_verb', 'grammar', 'clarification_requested')
    reply = r.reply(posted['message_id'])
    assert reply is not None
    for m in (a, b):
        assert m.id in reply.text
    assert 'Ship it' in reply.text
    assert r.effect(posted['seq']) == 'ambiguous:clarification_requested'


def test_a_single_match_still_resolves_as_before(make, monkeypatch):
    # pin: resolve() returns the one mission, the grammar answers with its card, and the
    # ambiguity helper is never asked (it only runs when resolve() is None).
    asked = []
    real = grammar.ambiguous_missions
    monkeypatch.setattr(grammar, 'ambiguous_missions',
                        lambda conn, text: asked.append(text) or real(conn, text))
    r = make()
    m = r.mission(title='Ship it')
    r.mission(title='Other work')
    posted = r.post(CANCEL)
    assert r.pass_once()['changed'] is True
    assert r.calls.specs == [] and asked == []
    assert r.one(entities.Mission, m.id).state == 'CREATED'
    it = r.intent(posted['message_id'])
    assert (it.via, it.resolution, it.reason) == ('grammar', 'answered', 'cancel')
    assert r.reply(posted['message_id']).text.startswith('Cancel "Ship it"?')


def test_the_ambiguity_helper_is_asked_only_when_resolve_gave_none(make, monkeypatch):
    calls = []
    real = grammar.ambiguous_missions

    def spy(conn, text):
        calls.append(text)
        return real(conn, text)
    monkeypatch.setattr(grammar, 'ambiguous_missions', spy)

    r = make()
    r.mission(title='Ship it')
    r.mission(title='Ship it' + ZWJ)
    r.post(CANCEL)
    assert r.pass_once()['changed'] is True
    assert calls == [CANCEL]                                    # asked once, when resolve gave None


def test_the_example_in_the_reply_repeats_the_users_verb_not_cancel(make):
    # a "pause" must not be answered with an example that would cancel the mission
    r = make()
    a = r.mission(title='Ship it')
    r.mission(title='Ship it' + ZWJ)
    posted = r.post('pause Ship it')
    r.pass_once()
    text = r.reply(posted['message_id']).text
    assert '"pause %s"' % a.id in text or 'pause mission' in text
    assert 'cancel' not in text
