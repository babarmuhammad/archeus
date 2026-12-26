"""The PROPOSE slash commands over a real Core (P28 S6, T-153 section 3): `/stop`,
`/pause`, `/resume` (alias `/rigioca`) and `/cancel` post the plain-text verb. The
slash form and the plain form ask the same card, and nothing moves until that card
is confirmed. `//stop` is plain text."""

import pytest

from archeus.core import ports
from archeus.core.application import authorization, commands, queries
from archeus.core.application.conversation import post_message
from archeus.core.domain import entities
from archeus.core.domain.values import Ref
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


def _chat(r, title):
    return r.run(commands.create_mission, title=title, objective='o', project_id=None,
                 origin='conversation')['id']


def _starts(r, mid):
    return r.read(lambda c: [x.entity.state for x in rows.where(c, entities.Approval,
                                                               mission_id=mid)
                             if x.entity.kind == 'start'])


def _route_decisions(r):
    return r.read(lambda c: len(list(rows.where(c, entities.RouteDecision))))


def test_start_asks_the_card_the_plain_verb_asks_and_moves_nothing(make):
    r = make([brain()])
    alpha, beta = _chat(r, 'Alpha work'), _chat(r, 'Beta work')
    decisions = _route_decisions(r)
    _, slashed = _say(r, '/start Alpha work')
    _, plained = _say(r, 'start Beta work')
    assert _starts(r, alpha) == ['PENDING'] and _state(r, alpha) == 'CREATED'
    assert _starts(r, beta) == ['PENDING'] and _state(r, beta) == 'CREATED'
    assert _card_types(slashed) == _card_types(plained)
    assert slashed['text'].replace('Alpha work', 'M') == plained['text'].replace('Beta work', 'M')
    assert _route_decisions(r) == decisions                  # no brain call


def test_a_second_start_adds_no_approval_while_the_first_waits(make):
    r = make([brain()])
    alpha = _chat(r, 'Alpha work')
    _say(r, '/start Alpha work')
    _say(r, '/start Alpha work')
    assert _starts(r, alpha) == ['PENDING'] and _state(r, alpha) == 'CREATED'


@pytest.mark.parametrize('text', ['/start', '/start Nobody', '/start Dup'])
def test_start_without_a_mission_it_can_name_is_refused_and_nothing_is_recorded(make, text):
    r = make([brain()])
    _chat(r, 'Dup')
    _chat(r, 'Dup')
    with pytest.raises(ValueError, match='Nothing sent'):
        r.run(post_message, text=text)
    assert r.read(lambda c: list(rows.where(c, entities.Message))) == []


def test_start_of_a_mission_already_under_way_gets_the_plain_answer(make):
    r = make([brain()])
    mid = _chat(r, 'Alpha work')
    _set(r, mid, state='UNDERSTANDING')
    _, slashed = _say(r, '/start Alpha work')
    _, plained = _say(r, 'start Alpha work')
    assert slashed['text'] == plained['text'] and 'cannot start' in slashed['text']
    assert _starts(r, mid) == [] and _state(r, mid) == 'UNDERSTANDING'


def test_start_of_a_mission_that_needs_no_approval_starts_it_as_the_chat_path_does(make):
    r = make([brain()])
    mid = r.run(commands.create_mission, title='Api work', objective='o', project_id=None,
                origin='api')['id']
    _say(r, '/start Api work')
    assert _starts(r, mid) == [] and _state(r, mid) != 'CREATED'


def test_a_declined_start_is_asked_again_by_slash_once_and_no_more(make):
    r = make([brain()])
    alpha = _chat(r, 'Alpha work')
    _say(r, '/start Alpha work')
    (a,) = r.read(lambda c: [x.entity for x in rows.where(c, entities.Approval,
                                                         mission_id=alpha)])
    r.user = Ref('user_device', r.db.writer.execute(commands.register_principal, {
        'kind': 'user_device', 'scopes': ['observe', 'control', 'approve']})['id'])
    r.run(authorization.Authorization(missions=commands.Missions(
        policy=ports.AllowAllPolicy())).decide, approval_id=a.id, decision='reject',
        action_hash=a.action_hash)
    assert _starts(r, alpha) == ['REJECTED'] and _state(r, alpha) == 'CREATED'
    _say(r, '/start Alpha work')
    _say(r, '/start Alpha work')
    assert _starts(r, alpha) == ['REJECTED', 'PENDING'] and _state(r, alpha) == 'CREATED'


def _intent_resolutions(r):
    return r.read(lambda c: [x.entity.resolution for x in rows.where(c, entities.Intent)])


def test_start_says_each_outcome_in_its_own_words_and_resolves_it(make, monkeypatch):
    r = make([brain()])
    alpha = _chat(r, 'Alpha work')
    _, reply = _say(r, '/start Alpha work')
    assert reply['text'] == 'Start "Alpha work"? Confirm it on the card.'
    assert _intent_resolutions(r) == ['answered']
    api = r.run(commands.create_mission, title='Api work', objective='o', project_id=None,
                origin='api')['id']
    _, started = _say(r, '/start Api work')
    assert started['text'].startswith('Started "Api work": it is ')
    assert _state(r, api) != 'CREATED'
    assert _intent_resolutions(r)[-1] == 'mission_updated'
    monkeypatch.setattr(authorization.Authorization, 'request_start',
                        lambda self, tx, actor, mission_id: {'started': False,
                                                             'waiting': 'policy_denied'})
    _say(r, '/start Alpha work')
    assert _intent_resolutions(r)[-1] == 'declined'
    assert _state(r, alpha) == 'CREATED'


def _start_approval_ids(r, mid):
    return r.read(lambda c: [x.entity.id for x in rows.where(c, entities.Approval,
                                                            mission_id=mid)
                             if x.entity.kind == 'start'])


def test_a_refused_start_offers_no_approve_card_for_the_start_it_refused(make, monkeypatch):
    r = make([brain()])
    alpha = _chat(r, 'Alpha work')
    _say(r, '/start Alpha work')
    assert _starts(r, alpha) == ['PENDING']
    monkeypatch.setattr(authorization.Authorization, 'request_start',
                        lambda self, tx, actor, mission_id: {'started': False,
                                                             'waiting': 'policy_denied'})
    _, reply = _say(r, '/start Alpha work')
    assert _card_types(reply) == []


def test_start_of_a_mission_already_under_way_resolves_as_declined(make):
    r = make([brain()])
    mid = _chat(r, 'Alpha work')
    _set(r, mid, state='UNDERSTANDING')
    _say(r, '/start Alpha work')
    assert _intent_resolutions(r) == ['declined']


def test_a_start_ask_shows_one_approval_card_for_the_approval_it_asks(make):
    r = make([brain()])
    alpha = _chat(r, 'Alpha work')
    _say(r, '/start Alpha work')
    (aid,) = _start_approval_ids(r, alpha)
    shown = r.read(lambda c: [x.entity.id for x in rows.where(c, entities.Message)
                              for k in x.entity.cards
                              if k['type'] == 'approval' and k['ref']['id'] == aid])
    assert len(shown) == 1


def test_a_repeat_start_shows_the_start_card_again_in_its_reply(make):
    r = make([brain()])
    alpha = _chat(r, 'Alpha work')
    _say(r, '/start Alpha work')
    (aid,) = _start_approval_ids(r, alpha)
    _, reply = _say(r, '/start Alpha work')
    assert _card_types(reply) == ['approval']
    assert {'kind': 'approval', 'id': aid} in [ln['ref'] for ln in reply['links']]


@pytest.mark.parametrize('token', ['policy_denied', 'declined'])
def test_a_refused_start_names_the_reason_in_words_not_the_raw_token(make, monkeypatch, token):
    r = make([brain()])
    alpha = _chat(r, 'Alpha work')
    monkeypatch.setattr(authorization.Authorization, 'request_start',
                        lambda self, tx, actor, mission_id: {'started': False,
                                                             'waiting': token})
    _, reply = _say(r, '/start Alpha work')
    assert token not in reply['text']
    assert reply['text'].startswith('"Alpha work" cannot start now: ')


def test_a_started_start_shows_the_mission_card_and_links_it(make):
    r = make([brain()])
    api = r.run(commands.create_mission, title='Api work', objective='o', project_id=None,
                origin='api')['id']
    _, started = _say(r, '/start Api work')
    assert _card_types(started) == ['mission']
    assert {'kind': 'mission', 'id': api} in [ln['ref'] for ln in started['links']]


def _poster(r, posted):
    (m,) = [x for x in r.all(entities.Message) if x.id == posted['message_id']]
    return m.principal_id


def test_a_typed_start_that_asks_names_the_poster_as_requester_and_decider(make):
    r = make([brain()])
    alpha = _chat(r, 'Alpha work')
    posted, _ = _say(r, '/start Alpha work')
    poster = _poster(r, posted)
    (aid,) = _start_approval_ids(r, alpha)
    assert r.all(entities.Approval, id=aid)[0].requested_by == poster
    starts = [d for d in r.all(entities.PolicyDecision, mission_id=alpha) if d.stage == 'start']
    assert [d.principal['id'] for d in starts] == [poster]


def test_a_typed_start_under_an_allowing_profile_names_the_poster_in_its_events(make):
    r = make([brain()])
    alpha = _chat(r, 'Alpha work')
    posted, _ = _say(r, '/start Alpha work')
    poster = _poster(r, posted)
    r.run(authorization.set_profile, actor=Ref('user_device', poster), scope='user',
          profile='autonomous')
    posted, reply = _say(r, '/start Alpha work')
    assert reply['text'].startswith('Started "Alpha work"')
    starts = [d for d in r.all(entities.PolicyDecision, mission_id=alpha) if d.stage == 'start']
    assert starts[-1].outcome == 'allow' and starts[-1].principal['id'] == poster
    actors = [e['actor']['id'] for e in r.read(queries.events)
              if e['type'] == 'mission.state_changed' and e['subject']['id'] == alpha]
    assert actors and set(actors) == {poster}
