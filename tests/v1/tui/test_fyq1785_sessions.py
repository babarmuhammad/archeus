"""Finding a session and saying which mission it continues, in the terminal
client. Core is a stub."""

from archeus.cli._api import endpoints
from archeus.cli.tui import client as C

from .test_acceptance import _StubApp

LIST = {'view': 'control', 'section': 'sessions'}
ONE = {'view': 'object', 'kind': 'session', 'id': 'ses_a', 'tab': None}


def _session(id_, **more):
    return dict({'id': id_, 'harness_id': 'fake_a', 'mode': 'manual', 'state': 'CLOSED',
                 'workspace_id': 'ws', 'cwd': '/w', 'version': 1, 'project_id': None,
                 'mission_id': None, 'account_id': None}, **more)


def _app(sessions, scopes=('observe', 'control'), route=LIST, refuse=None):
    mission = {'workspace_id': 'ws', 'project_id': 'prj_1', 'state': 'EXECUTING'}
    data = {
        endpoints.list_sessions(): {'sessions': sessions},
        endpoints.list_projects(): {'projects': [{'id': 'prj_1', 'name': 'Lighthouse'}]},
        endpoints.list_missions(): {'missions': [
            dict(mission, id='msn_1', title='Repair the lamp'),
            dict(mission, id='msn_2', title='Elsewhere', project_id=None),
            dict(mission, id='msn_3', title='Over', state='COMPLETED'),
            dict(mission, id='msn_4', title='Paint the door')]},
        endpoints.list_accounts(): {'accounts': [{'id': 'acc_1', 'label': 'work'}]},
        endpoints.sync(): {'client': {'name': 'x', 'origin': 'local', 'scopes': list(scopes)},
                           'core': {'instance': 'i'}, 'floor_seq': 0, 'head_seq': 0}}
    data.update({endpoints.get_session(x['id']): x for x in sessions})
    app = _StubApp(data)
    app.sent = []

    def post(path, body):
        app.sent.append((path, body))
        if refuse:
            raise C.CoreError(403, 'not_permitted', {'why': refuse})
        return {}
    app.core.post = post
    app.go(route)
    app.frame()
    return app


def _text(app):
    app.frame()
    return ' '.join(' '.join(x['text'] for x in app._doc.lines).split())


def _act(app, label):
    app.frame()
    return next((a for a in app._doc.acts if a['label'] == label), None)


def _ids(app):
    app.frame()
    return [x['target'][2] for x in app._doc.lines if x['target']]


def test_search_and_filters_find_a_session_and_are_kept():
    app = _app([
        _session('ses_a', project_id='prj_1', account_id='acc_1', title='Tidal tables'),
        _session('ses_b', mission_id='msn_1', project_id='prj_1'),
        _session('ses_c', state='OPEN', launch_error='no terminal'),
        _session('ses_d', archived_at='2026-12-01T00:00:00Z')])
    said = _text(app)
    assert '4 of 4' in said and 'Lighthouse' in said and 'no project' in said
    assert 'Account work' in said and 'acc_1' not in said
    assert _act(app, 'Clear filters') is None
    for typed, want in (({'q': 'tidal'}, ['ses_a']), ({'q': 'lighthouse'}, ['ses_a', 'ses_b']),
                        ({'q': 'LAMP'}, ['ses_b']), ({'state': 'launch failed'}, ['ses_c']),
                        ({'state': 'Archived'}, ['ses_d']),
                        ({'project': 'Lighthouse', 'account': 'work'}, ['ses_a'])):
        app.execute(_act(app, 'Find'), typed)
        assert _ids(app) == want, typed
    app.go(ONE)
    app.go(LIST)
    assert _ids(app) == ['ses_a']                       # Back keeps them
    app.execute(_act(app, 'Find'), {'q': 'zzz', 'state': 'closed'})
    said = _text(app)
    assert '0 of 4' in said and 'search “zzz”' in said and 'state closed' in said.lower()
    app.execute(_act(app, 'Clear filters'), {})
    assert len(_ids(app)) == 4


def test_the_first_hundred_and_the_rest_on_request():
    app = _app([_session('ses_%03d' % i) for i in range(101)])
    assert len(_ids(app)) == 100 and '101 of 101' in _text(app)
    app.execute(_act(app, 'Show more'), {})
    assert len(_ids(app)) == 101 and _act(app, 'Show more') is None


def test_a_list_that_could_not_be_read_is_not_an_empty_one():
    app = _app([])
    del app.core.data[endpoints.list_sessions()]
    app.cache.clear()
    said = _text(app)
    assert 'unavailable' in said and 'No session' not in said


def test_link_change_take_back_and_the_refusal():
    app = _app([_session('ses_a', project_id='prj_1')], route=ONE)
    assert 'Not for a mission' in _text(app) and _act(app, 'Not for a mission') is None
    app.execute(_act(app, 'Continue mission'), {'mission': 'Repair the lamp'})
    path, body = app.sent.pop()
    assert path == endpoints.link_session('ses_a') and body['mission_id'] == 'msn_1'
    for other in ('Elsewhere', 'Over'):                 # another project's, a finished one
        app.execute(_act(app, 'Continue mission'), {'mission': other})
        assert not app.sent and app.status[2]

    app = _app([_session('ses_a', project_id='prj_1', mission_id='msn_1')], route=ONE)
    assert 'Continues mission: Repair the lamp' in _text(app)
    app.execute(_act(app, 'Change mission'), {'mission': 'Paint the door'})
    assert app.sent.pop()[1]['mission_id'] == 'msn_4'
    app.execute(_act(app, 'Not for a mission'), {})
    assert app.sent.pop()[1]['mission_id'] is None

    app = _app([_session('ses_a', project_id='prj_1')], route=ONE, refuse='not of this project')
    app.execute(_act(app, 'Continue mission'), {'mission': 'msn_1'})
    assert app.status[2] and 'not of this project' in app.status[0]


def test_an_execution_keeps_the_mission_it_ran_for():
    app = _app([_session('ses_a', project_id='prj_1', mission_id='msn_1', mode='headless')],
               route=ONE)
    assert 'Continues mission: Repair the lamp' in _text(app)
    assert _act(app, 'Change mission') is None and _act(app, 'Not for a mission') is None


def test_without_control_no_link_command_and_the_reason():
    app = _app([_session('ses_a', project_id='prj_1')], scopes=('observe',), route=ONE)
    assert _act(app, 'Continue mission') is None
    assert 'does not hold the “control” scope' in _text(app)
