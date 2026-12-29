"""Making and trying a scheduled automation from the terminal client."""
import json

from archeus.cli._api import endpoints

from .conftest import app_on, core, plain, press, row  # noqa: F401 (fixture)
from .test_acceptance import _StubApp


def _app(core):  # noqa: F811
    app = app_on(core, size=(100, 80))
    app.go({'view': 'control', 'section': 'automations'})
    app.frame()
    return app


def _new(app):
    app.frame()
    return next(a for a in app._doc.acts if a['label'] == 'New automation')


def _type(app, *answers):
    for text in answers:
        for _ in range(len(app.mode['buf'])):
            press(app, 'back')
        press(app, *text, 'enter')


def _stored(core):  # noqa: F811
    return core.http('GET', '/v1/automations').json()['automations']


def _said(app):
    return ' '.join(plain(app).split())


def test_create_try_and_turn_on(core):  # noqa: F811
    app = _app(core)
    assert 'N makes a scheduled automation' in _said(app) and 'CLI' not in _said(app)
    press(app, 'N')
    assert 'Name' in plain(app)
    # Core refuses the placeholder, in its own words, and keeps what was typed
    _type(app, 'Nightly', '', '2', 'hours', 'Run {nope}', 'Run the tests', 'All pass; Report read')
    assert 'is not a placeholder' in plain(app) and not _stored(core)
    press(app, 'N')
    assert app.mode['buf'] == 'Nightly'
    _type(app, 'Nightly', '', '2', 'hours', 'Run the tests', 'Run the tests', 'All pass; Report read')
    a, = _stored(core)
    assert a['state'] == 'DRAFT' and a['project_id'] is None
    assert a['trigger'] == {'kind': 'schedule', 'every': '2h'}
    assert a['template']['success_criteria'] == [{'text': 'All pass', 'check': 'human'},
                                                 {'text': 'Report read', 'check': 'human'}]
    assert 'Created as Draft' in _said(app)
    said = _said(app)
    assert 'Every 2 hours' in said and '"kind"' not in said
    assert 'Start a mission “Run the tests”: Run the tests (2 success criteria)' in said
    assert 'nothing happens until you turn it on' in said

    row(app, lambda x: any(k['label'] == 'Try it' for k in x['acts']))
    press(app, 'T')
    said = _said(app)
    assert 'would have come due 360 times' in said and 'Nothing was started' in said
    assert _stored(core)[0]['state'] == 'DRAFT'
    press(app, 'E')
    assert _stored(core)[0]['state'] == 'ENABLED'
    press(app, 'N')
    assert app.mode['buf'] == ''          # a created draft is not typed again


def test_what_core_would_not_take_is_not_sent_and_hidden_projects_are_left_out():
    app = _StubApp({
        endpoints.list_automations(): {'automations': [], 'quarantined': []},
        endpoints.list_projects(): {'projects': [
            {'id': 'prj_1', 'name': 'one'}, {'id': 'prj_2', 'name': 'gone', 'hidden_at': 'x'}]},
        endpoints.sync(): {'client': {'scopes': ['observe', 'admin']}}})
    sent = []

    def post(path, body):
        sent.append((path, dict(body)))
        from archeus.cli.tui import client as C
        raise C.CoreError(0, 'network', {'why': 'TimeoutError'})
    app.core.post = post
    app.go({'view': 'control', 'section': 'automations'})
    good = {'name': 'n', 'project': '', 'count': '1', 'unit': 'd', 'title': 't',
            'objective': 'o', 'criteria': ''}
    for bad in ({'count': '8'}, {'count': '0'}, {'count': 'x'}, {'unit': 'weeks'},
                {'project': 'gone'}, {'name': ' '}):
        app.execute(_new(app), dict(good, **bad))
        assert not sent, (bad, json.dumps(sent))
    app.execute(_new(app), dict(good, project='one'))
    app.execute(_new(app), dict(good, project='one'))
    assert [p for p, _b in sent] == [endpoints.create_automation()] * len(sent) and len(sent) >= 2
    assert len({b['idempotency_key'] for _p, b in sent}) == 1     # the same words, one command
    assert sent[0][1]['project_id'] == 'prj_1' and sent[0][1]['trigger']['every'] == '1d'


def test_trying_an_event_automation_names_the_events():
    a = {'id': 'aut_1', 'name': 'rule', 'state': 'ENABLED', 'version': 1,
         'trigger': {'kind': 'event', 'type': 'mission.created', 'where': {}},
         'template': {'title': 't', 'objective': 'o'}}
    app = _StubApp({
        endpoints.list_automations(): {'automations': [a], 'quarantined': []},
        endpoints.get_automation('aut_1'): dict(a, runs=[]),
        endpoints.simulate_automation('aut_1'): {
            'automation_id': 'aut_1', 'days': 30, 'examined': 3, 'matched': [
                {'seq': 7, 'at': '2026-12-20T10:00:00Z', 'denied': False,
                 'subject': {'kind': 'mission', 'id': 'msn_1'}},
                {'seq': 9, 'at': '2026-12-21T10:00:00Z', 'denied': True,
                 'subject': {'kind': 'mission', 'id': 'msn_2'}}]},
        endpoints.sync(): {'client': {'scopes': ['observe']}}})
    app.go({'view': 'control', 'section': 'automations'})
    assert 'When a mission.created event happens' in _said(app)
    app.execute(next(x for r in app._doc.lines for x in r['acts'] if x['label'] == 'Try it'), {})
    said = _said(app)
    assert 'fired on 2 of 3 events' in said and 'Event 7' in said and 'msn_1' in said
    assert 'an agent’s own run produced it' in said and 'Nothing was started' in said
