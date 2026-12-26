"""B10's cards in the TUI's conversation (P19 B10, C-33, G2, G5): the
emergency-stop card runs the strip's own command, the stop card posts the
confirming turn naming its own message, and the route explanation card shows
the RouteDecision's own words."""

from archeus.cli._api import endpoints

from .test_acceptance import _StubApp

MID, RD = 'msn_1', 'rtd_1'


def _app(mission_state='EXECUTING', armed=True):
    msgs = {'messages': [
        {'id': 'msg_1', 'author': 'archeus', 'text': 'Confirm it on the card.',
         'created_at': '2026-10-03T12:00:00Z',
         'cards': [{'type': 'estop', 'ref': {'kind': 'workspace', 'id': 'wsp_global'}}],
         'links': []},
        {'id': 'msg_2', 'author': 'archeus', 'text': 'Confirm it on the card.',
         'created_at': '2026-10-03T12:00:01Z',
         'cards': [{'type': 'stop', 'ref': {'kind': 'mission', 'id': MID}, 'based_on': 2}],
         'links': [{'ref': {'kind': 'mission', 'id': MID}}]},
        {'id': 'msg_3', 'author': 'archeus', 'text': 'Chosen: account A.',
         'created_at': '2026-10-03T12:00:02Z',
         'cards': [{'type': 'route_explanation', 'ref': {'kind': 'route_decision', 'id': RD}}],
         'links': []}]}
    app = _StubApp({
        endpoints.get_mission(MID): {'id': MID, 'title': 'Ship', 'state': mission_state,
                                     'objective': 'o', 'version': 2},
        endpoints.get_mission_plan(MID): {'versions': [], 'plan': {'tasks': []}},
        endpoints.list_messages(MID): msgs,
        endpoints.status(): {'armed': armed},
        endpoints.get_route_decision(RD): {'id': RD, 'explanation': 'Chosen: account A, the '
                                                                    'only one eligible.'},
        endpoints.attention_items(): {'items': [], 'count': 0}, endpoints.digest(): {'groups': []},
        endpoints.sync(): {'client': {'scopes': ['observe', 'control', 'approve'],
                                      'capabilities': {'step_up': 'local'}}}})
    app.open('mission', MID, 'now')
    app.frame()
    return app


def _acts(app):
    return {a['label']: a for x in app._doc.lines for a in x['acts']
            if a['label'] in ('Emergency stop', 'Stop mission')}


def test_the_estop_card_runs_the_strips_command_and_says_when_it_is_engaged():
    app = _app()
    acts = _acts(app)
    assert acts['Emergency stop']['scope'] == 'control'
    sent = []
    app.core.post = lambda path, body: sent.append((path, body)) or {}
    acts['Emergency stop']['run']('k1', {})
    assert sent == [(endpoints.estop(), {'idempotency_key': 'k1'})]
    engaged = _app(armed=False)
    assert 'Emergency stop' not in _acts(engaged)
    assert 'The emergency stop is engaged.' in '\n'.join(engaged.frame())


def test_the_stop_card_posts_the_confirming_turn_naming_its_own_message():
    app = _app()
    act = _acts(app)['Stop mission']
    assert act['disabled'] is None and act['scope'] == 'control'
    sent = []
    app.core.post = lambda path, body: sent.append((path, body)) or {}
    act['run']('k2', {})
    assert sent == [(endpoints.post_message(MID), {
        'text': 'stop', 'confirm': {'message_id': 'msg_2'}, 'idempotency_key': 'k2'})]
    assert 'cancelled' in _acts(_app('CANCELLED'))['Stop mission']['disabled']


def test_the_route_explanation_card_is_the_records_own_words():
    assert 'Chosen: account A, the only one eligible.' in '\n'.join(_app().frame())


def _change_app(since='2026-10-03T12:00:00Z'):
    body = {'preferred_accounts': ['acc_1'], 'forbidden_accounts': [], 'preferred_harnesses': [],
            'forbidden_harnesses': []}
    msgs = {'messages': [{'id': 'msg_9', 'author': 'archeus', 'text': 'Confirm it on the card.',
                          'created_at': '2026-10-03T12:00:03Z', 'links': [], 'cards': [
        {'type': 'change', 'ref': {'kind': 'mission', 'id': MID}, 'scope': 'mission',
         'says': 'Use account "Shared" for "Ship": it is used only when you name it.',
         'command': {'name': 'setMissionResources', 'id': MID, 'body': body},
         'based_on': '2026-10-03T12:00:00Z'},
        {'type': 'change', 'ref': {'kind': 'account', 'id': 'acc_2'}, 'scope': 'standing',
         'says': 'Never use account "A" unless you name it.',
         'command': {'name': 'setResourcePolicy', 'id': 'acc_2',
                     'body': {'consumption': 'explicit_only'}}, 'based_on': None}]}]}
    app = _StubApp({
        endpoints.get_mission(MID): {'id': MID, 'title': 'Ship', 'state': 'EXECUTING',
                                     'objective': 'o', 'version': 2,
                                     'resource_preferences': {'since': since}},
        endpoints.get_mission_plan(MID): {'versions': [], 'plan': {'tasks': []}},
        endpoints.list_messages(MID): msgs,
        endpoints.attention_items(): {'items': [], 'count': 0}, endpoints.digest(): {'groups': []},
        endpoints.sync(): {'client': {'scopes': ['observe', 'control', 'approve', 'admin'],
                                      'capabilities': {'step_up': 'local'}}}})
    app.open('mission', MID, 'now')
    app.frame()
    return app, body


def test_a_change_card_runs_the_existing_admin_route_with_cores_own_body():
    app, body = _change_app()
    acts = {a['label']: a for x in app._doc.lines for a in x['acts']
            if a['label'] in ('Set routing preferences', 'Save policy')}
    assert {a['scope'] for a in acts.values()} == {'admin'}
    sent = []
    app.core.post = lambda path, b: sent.append((path, b)) or {}
    acts['Set routing preferences']['run']('k1', {})
    acts['Save policy']['run']('k2', {})
    assert sent == [(endpoints.set_mission_resources(MID), dict(body, idempotency_key='k1')),
                    (endpoints.set_resource_policy('acc_2'),
                     {'consumption': 'explicit_only', 'idempotency_key': 'k2'})]


def test_a_missions_change_card_closes_once_its_resources_were_set_again():
    app, _body = _change_app(since='2026-10-03T13:00:00Z')
    (act,) = [a for x in app._doc.lines for a in x['acts']
              if a['label'] == 'Set routing preferences']
    assert 'set again' in act['disabled']


def test_a_change_card_with_an_unknown_command_offers_no_save_and_posts_nothing():
    msgs = {'messages': [{'id': 'msg_9', 'author': 'archeus', 'text': 'Confirm it on the card.',
                          'created_at': '2026-10-03T12:00:03Z', 'links': [], 'cards': [
        {'type': 'change', 'ref': {'kind': 'account', 'id': 'acc_2'}, 'scope': 'standing',
         'says': 'Do something unknown.',
         'command': {'name': 'bogus', 'id': 'acc_2', 'body': {'consumption': 'explicit_only'}},
         'based_on': None}]}]}
    app = _StubApp({
        endpoints.get_mission(MID): {'id': MID, 'title': 'Ship', 'state': 'EXECUTING',
                                     'objective': 'o', 'version': 2},
        endpoints.get_mission_plan(MID): {'versions': [], 'plan': {'tasks': []}},
        endpoints.list_messages(MID): msgs,
        endpoints.attention_items(): {'items': [], 'count': 0}, endpoints.digest(): {'groups': []},
        endpoints.sync(): {'client': {'scopes': ['observe', 'control', 'approve', 'admin'],
                                      'capabilities': {'step_up': 'local'}}}})
    app.open('mission', MID, 'now')
    app.frame()
    sent = []
    app.core.post = lambda path, b: sent.append((path, b)) or {}
    labels = [a['label'] for x in app._doc.lines for a in x['acts']]
    assert 'Save policy' not in labels and 'Set routing preferences' not in labels
    assert sent == []


def _verb_app(verb, state='EXECUTING'):
    """A pause, resume or cancel card as Core writes it (A-PAUSE-1206: asked with a card)."""
    msgs = {'messages': [
        {'id': 'msg_4', 'author': 'archeus', 'text': 'Confirm it on the card.',
         'created_at': '2026-10-03T12:00:04Z', 'links': [],
         'cards': [{'type': verb, 'ref': {'kind': 'mission', 'id': MID},
                    'says': 'Pause "Ship"? Confirm it on the card.', 'based_on': 2}]}]}
    app = _StubApp({
        endpoints.get_mission(MID): {'id': MID, 'title': 'Ship', 'state': state,
                                     'objective': 'o', 'version': 2},
        endpoints.get_mission_plan(MID): {'versions': [], 'plan': {'tasks': []}},
        endpoints.list_messages(MID): msgs,
        endpoints.attention_items(): {'items': [], 'count': 0}, endpoints.digest(): {'groups': []},
        endpoints.sync(): {'client': {'scopes': ['observe', 'control'],
                                      'capabilities': {'step_up': 'local'}}}})
    app.open('mission', MID, 'now')
    app.frame()
    return app


def test_a_pause_card_posts_the_verb_confirming_its_own_message():
    app = _verb_app('pause')
    assert 'Pause "Ship"? Confirm it on the card.' in '\n'.join(app.frame())
    (act,) = [a for x in app._doc.lines for a in x['acts'] if a['label'] == 'Pause mission']
    assert act['scope'] == 'control'
    sent = []
    app.core.post = lambda path, body: sent.append((path, body)) or {}
    act['run']('k3', {})
    assert sent == [(endpoints.post_message(MID), {
        'text': 'pause', 'confirm': {'message_id': 'msg_4'}, 'idempotency_key': 'k3'})]


def test_a_resume_and_a_cancel_card_each_offer_their_own_verb():
    for verb, label in (('resume', 'Resume mission'), ('cancel', 'Cancel mission')):
        # fyq1537: cancel is pinned from PLANNING, a state Core reaches (EXECUTING has no edge)
        app = _verb_app(verb, state='PAUSED' if verb == 'resume' else 'PLANNING')
        (act,) = [a for x in app._doc.lines for a in x['acts'] if a['label'] == label]
        sent = []
        app.core.post = lambda path, body, sent=sent: sent.append((path, body)) or {}
        act['run']('k4', {})
        assert sent == [(endpoints.post_message(MID), {
            'text': verb, 'confirm': {'message_id': 'msg_4'}, 'idempotency_key': 'k4'})]
