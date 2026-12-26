"""fyq1601 (owner Q139): the TUI's cancel act collects the step-up PIN from a paired client
that has one, and is disabled on a client that has none; the stop, pause and resume acts
ask for no PIN. A refused cancel does not mark its card as confirmed."""

import pytest

from archeus.cli._api import endpoints

from .test_acceptance import _StubApp

MID = 'msn_1'


def _app(verb, capability, state='PLANNING', held_from=None):
    card = {'type': verb, 'ref': {'kind': 'mission', 'id': MID}, 'based_on': 2,
            'says': '%s? Confirm.' % verb.title()}
    msgs = {'messages': [{'id': 'msg_4', 'author': 'archeus', 'text': 'Confirm it on the card.',
                          'created_at': '2026-10-03T12:00:04Z', 'links': [], 'cards': [card]}]}
    app = _StubApp({
        endpoints.get_mission(MID): {'id': MID, 'title': 'Ship', 'state': state,
                                     'held_from': held_from, 'objective': 'o', 'version': 2},
        endpoints.get_mission_plan(MID): {'versions': [], 'plan': {'tasks': []}},
        endpoints.list_messages(MID): msgs,
        endpoints.attention_items(): {'items': [], 'count': 0}, endpoints.digest(): {'groups': []},
        endpoints.sync(): {'client': {'scopes': ['observe', 'control'],
                                      'capabilities': {'step_up': capability}}}})
    app.open('mission', MID, 'now')
    app.frame()
    return app


def _act(app, label):
    (act,) = [a for x in app._doc.lines for a in x['acts'] if a['label'] == label]
    return act


def test_a_cancel_card_on_a_paired_pin_client_asks_for_the_pin():
    act = _act(_app('cancel', 'pin'), 'Cancel mission')
    assert act['disabled'] is None
    assert [f[0] for f in act['fields']] == ['step_up']


def test_a_cancel_card_sends_the_pin_with_the_confirmation():
    app = _app('cancel', 'pin')
    sent = []
    app.core.post = lambda path, body: sent.append(body) or {}
    _act(app, 'Cancel mission')['run']('k1', {'step_up': '482913'})
    assert sent == [{'text': 'cancel', 'idempotency_key': 'k1',
                     'confirm': {'message_id': 'msg_4'}, 'step_up': '482913'}]


def test_a_refused_cancel_does_not_mark_its_card_confirmed():
    app = _app('cancel', 'pin')

    def refuse(path, body):
        raise RuntimeError('422 guard_failed')
    app.core.post = refuse
    with pytest.raises(RuntimeError):
        _act(app, 'Cancel mission')['run']('k1', {})
    assert 'msg_4' not in app.ui.get('confirmed_cards', ())


def test_a_cancel_card_on_a_local_client_asks_for_no_pin():
    act = _act(_app('cancel', 'local'), 'Cancel mission')
    assert act['disabled'] is None and act['fields'] == []


def test_a_cancel_card_on_a_client_without_a_pin_is_disabled():
    act = _act(_app('cancel', 'none'), 'Cancel mission')
    assert act['disabled'] and 'no PIN' in act['disabled']


@pytest.mark.parametrize('verb', ['pause', 'resume'])
def test_a_pause_or_resume_card_asks_for_no_pin_on_a_pin_client(verb):
    state = 'EXECUTING' if verb == 'pause' else 'PAUSED'
    held = 'EXECUTING' if state == 'PAUSED' else None
    act = _act(_app(verb, 'pin', state=state, held_from=held), '%s mission' % verb.title())
    assert act['fields'] == [] and act['disabled'] is None
