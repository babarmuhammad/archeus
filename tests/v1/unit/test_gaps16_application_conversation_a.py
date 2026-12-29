"""T-1529: the challenge reply for work that conflicts with stored knowledge
(`archeus/core/application/conversation.py`: `_challenge` at 448-463, and the routing
into it from `apply_intent` at 371-403).

`lifecycle.load` answers from a dict of fake knowledge items, and `_set`, `_reply` and
`_card` results are recorded by monkeypatched module helpers, so every probe reads the
arguments the challenge writes. `apply_intent` is driven with its collaborators faked
and each downstream branch replaced by a marker. No database, no clock.
"""

from types import SimpleNamespace

import pytest

from archeus.core.application import conversation
from archeus.core.application.conversation import Conversations
from archeus.core.domain import entities
from archeus.infra.db.writer import NotFound


@pytest.fixture(autouse=True)
def no_private_project(monkeypatch):
    # the fakes here hold no Project rows (fyq1837)
    monkeypatch.setattr('archeus.core.context.assemble._private', lambda conn: set())


def _item(id_, type_, state, title):
    return SimpleNamespace(entity=SimpleNamespace(id=id_, type=type_, state=state, title=title))


@pytest.fixture
def world(monkeypatch):
    items = {
        'k1': _item('k1', 'DECISION', 'CONFIRMED', 'use postgres'),
        'k2': _item('k2', 'DECISION', 'CANDIDATE', 'use sqlite'),
    }
    calls = {'set': [], 'reply': []}

    def load(tx, cls, entity_id):
        if entity_id not in items:
            raise NotFound(entity_id)
        return items[entity_id]

    def fake_set(tx, actor, intent, **fields):
        calls['set'].append(fields)
        return intent

    def fake_reply(tx, actor, msg, intent, text, cards=(), links=()):
        calls['reply'].append({'text': text, 'cards': list(cards), 'links': list(links)})
        return {'resolution': 'clarification_requested'}

    monkeypatch.setattr(conversation.lifecycle, 'load', load)
    monkeypatch.setattr(conversation, '_set', fake_set)
    monkeypatch.setattr(conversation, '_reply', fake_reply)
    return calls


def _conflict(ref_id, why):
    return {'ref': {'kind': 'knowledge_item', 'id': ref_id}, 'why': why}


def _msg():
    return SimpleNamespace(id='m1', conversation_id='c1', in_reply_to=None)


def _challenge(conflicts):
    return Conversations(missions=None)._challenge(
        None, 'actor', _msg(), SimpleNamespace(id='i1'), {'conflicts': conflicts})


def test_labels_confirmed_and_candidate_conflicts_differently(world):
    _challenge([_conflict('k1', 'why1'), _conflict('k2', 'why2')])
    assert world['reply'][0]['text'] == (
        'This goes against the confirmed decision "use postgres" (k1): why1; and '
        'a decision recorded in meeting notes (not confirmed) "use sqlite" (k2): why2. '
        'Should I proceed anyway, or drop it?')


def test_unloadable_conflict_raises_before_any_write(world):
    with pytest.raises(NotFound):
        _challenge([_conflict('gone', 'why')])
    assert world['set'] == [] and world['reply'] == []


def test_conflicts_joined_in_order_with_and(world):
    _challenge([_conflict('k2', 'a'), _conflict('k1', 'b')])
    text = world['reply'][0]['text']
    assert text.index('(k2)') < text.index('(k1)')
    assert '; and ' in text


def test_intent_written_clarification_requested_with_challenged_ids(world):
    _challenge([_conflict('k1', 'a'), _conflict('k2', 'b')])
    assert world['set'] == [{'resolution': 'clarification_requested',
                             'reason': 'challenged: k1, k2'}]


def test_card_is_challenge_with_proceed_drop_choices(world):
    _challenge([_conflict('k1', 'a'), _conflict('k2', 'b')])
    assert world['reply'][0]['cards'] == [
        {'type': 'challenge', 'ref': {'kind': 'intent', 'id': 'i1'},
         'against': ['k1', 'k2'], 'choices': ['proceed', 'drop']}]


def test_one_link_per_against_id(world):
    _challenge([_conflict('k1', 'a'), _conflict('k2', 'b')])
    assert world['reply'][0]['links'] == [
        {'ref': {'kind': 'knowledge_item', 'id': 'k1'}},
        {'ref': {'kind': 'knowledge_item', 'id': 'k2'}}]


@pytest.fixture
def routed(monkeypatch):
    hits = []
    for name in ('_clarify', '_challenge', '_commit', '_answer', '_directive_alone'):
        monkeypatch.setattr(Conversations, name,
                            lambda self, *a, _n=name, **k: hits.append(_n) or _n)
    monkeypatch.setattr(conversation, '_user', lambda tx, mid: _msg())
    monkeypatch.setattr(conversation, '_intent',
                        lambda tx, actor, msg, **fields: SimpleNamespace(id='i1', **fields))
    monkeypatch.setattr(conversation, '_end', lambda *a, **k: None)
    monkeypatch.setattr(conversation, '_pending_clarification', lambda tx, r: None)
    monkeypatch.setattr(conversation, '_stale_target', lambda tx, p: [])
    monkeypatch.setattr(conversation, 'resolve_directive', lambda tx, d, h=(): (None, []))
    return hits


def _proposal(kind, conflicts=(), mentions=(), ambiguities=(), resource_directive=None):
    return {'kind': kind, 'project': None, 'target': None, 'conflicts': list(conflicts),
            'mentions': list(mentions), 'ambiguities': list(ambiguities),
            'resource_directive': resource_directive, 'confidence': 0.9}


def _apply(p):
    return Conversations(missions=None).apply_intent(
        SimpleNamespace(conn=None), actor='actor', message_id='m1', proposal=p,
        called={'route_decision_id': 'rd', 'context_package_id': 'cp', 'attempts': 1,
                'account_ref': None, 'usage': None})


@pytest.mark.parametrize('kind', ['new_work', 'continue_work'])
def test_conflicting_work_reaches_challenge(routed, kind):
    _apply(_proposal(kind, conflicts=[_conflict('k1', 'a')]))
    assert routed == ['_challenge']


@pytest.mark.parametrize('kind', ['idea', 'feedback'])
def test_conflicting_idea_or_feedback_goes_to_commit(routed, kind):
    _apply(_proposal(kind, conflicts=[_conflict('k1', 'a')]))
    assert routed == ['_commit']


@pytest.mark.parametrize('case', ['unresolved', 'material', 'stale', 'unnamed'])
def test_clarification_takes_precedence_over_challenge(routed, monkeypatch, case):
    p = _proposal('new_work', conflicts=[_conflict('k1', 'a')])
    if case == 'unresolved':
        p['mentions'] = [{'kind': 'project', 'name': 'x', 'ref': None}]
    elif case == 'material':
        p['ambiguities'] = [{'material': True, 'question': 'which?'}]
    elif case == 'stale':
        monkeypatch.setattr(conversation, '_stale_target', lambda tx, p: ['it moved on'])
    else:
        monkeypatch.setattr(conversation, 'resolve_directive', lambda tx, d, h=(): (None, ['q']))
    _apply(p)
    assert routed == ['_clarify']
