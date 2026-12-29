"""fyq1537: the pause, resume and cancel cards in the TUI conversation act only when Core
would take them (mission state and based_on), their keys stay apart from the mission
screen's acts, cancel asks first like Stop, the reread includes attention_items, a
confirmed card says so, and a card without `says` falls back to the mission reference.
The MCP isolation hint names the opt-in and the isolated case in the right order."""

from archeus.cli._api import endpoints

from .test_acceptance import _StubApp

MID = 'msn_1'


def _app(verb='pause', state='EXECUTING', based_on=2, version=2, says='Pause "Ship"? Confirm.'):
    card = {'type': verb, 'ref': {'kind': 'mission', 'id': MID}, 'based_on': based_on}
    if says is not None:
        card['says'] = says
    msgs = {'messages': [{'id': 'msg_4', 'author': 'archeus', 'text': 'Confirm it on the card.',
                          'created_at': '2026-10-03T12:00:04Z', 'links': [], 'cards': [card]}]}
    app = _StubApp({
        endpoints.get_mission(MID): {'id': MID, 'title': 'Ship', 'state': state,
                                     'objective': 'o', 'version': version},
        endpoints.get_mission_plan(MID): {'versions': [], 'plan': {'tasks': []}},
        endpoints.list_messages(MID): msgs,
        endpoints.attention_items(): {'items': [], 'count': 0}, endpoints.digest(): {'groups': []},
        endpoints.sync(): {'client': {'scopes': ['observe', 'control'],
                                      'capabilities': {'step_up': 'local'}}}})
    app.open('mission', MID, 'now')
    app.frame()
    return app


def _act(app, label):
    return [a for x in app._doc.lines for a in x['acts'] if a['label'] == label]


def test_a_pause_card_the_state_no_longer_allows_is_disabled():
    (act,) = _act(_app('pause', state='PAUSED'), 'Pause mission')
    assert act['disabled'] and 'paused' in act['disabled']


def test_a_cancel_card_from_a_state_core_refuses_is_disabled():
    (act,) = _act(_app('cancel', state='EXECUTING'), 'Cancel mission')
    assert act['disabled'] and 'executing' in act['disabled']


def test_a_card_on_a_superseded_version_is_disabled():
    (act,) = _act(_app('pause', based_on=2, version=3), 'Pause mission')
    assert act['disabled'] and 'not current' in act['disabled']


def test_every_key_on_the_screen_is_unique_with_a_pause_card_present():
    app = _app('pause')
    keys = [a['key'] for x in app._doc.lines for a in x['acts']] + [a['key'] for a in
                                                                    app._doc.acts]
    assert len(keys) == len(set(keys)), keys


def test_a_cancel_card_asks_for_confirmation_and_a_pause_card_does_not():
    (cancel,) = _act(_app('cancel', state='PLANNING'), 'Cancel mission')
    (pause,) = _act(_app('pause'), 'Pause mission')
    assert cancel['confirm'] and pause['confirm'] is None


def test_a_card_reread_includes_the_attention_items():
    (act,) = _act(_app('cancel', state='PLANNING'), 'Cancel mission')
    assert endpoints.attention_items() in act['reread']


def test_a_confirmed_card_says_it_is_already_confirmed():
    app = _app('pause')
    (act,) = _act(app, 'Pause mission')
    app.core.post = lambda path, body: {}
    act['run']('k1', {})
    app.frame()
    (again,) = _act(app, 'Pause mission')
    assert again['disabled'] == 'Already confirmed.'


def test_a_card_without_says_falls_back_to_the_mission_reference():
    app = _app('pause', says=None)
    text = '\n'.join(app.frame())
    assert 'mission msn_1' in text
    line = next(x for x in app._doc.lines if x['acts'] and x['acts'][0]['label'] == 'Pause mission')
    assert line['target'] is not None



def test_every_key_on_the_screen_is_unique_with_a_stop_card_present():
    # fyq1548: the stop card used S, the mission screen's own Stop key
    app = _app('stop')
    keys = [a['key'] for x in app._doc.lines for a in x['acts']] + [a['key'] for a in
                                                                    app._doc.acts]
    assert len(keys) == len(set(keys)), keys
