"""Starting a new session in a terminal window, from the terminal client. Core is
a stub: nothing is launched."""

from archeus.cli._api import endpoints

from .test_acceptance import _StubApp

PROJECT = {'id': 'prj_1', 'name': 'one', 'state': 'ACTIVE', 'root_paths': ['/work/one'],
           'repositories': [], 'version': 1}
HARNESSES = [
    {'id': 'gone', 'installed': False, 'capabilities': ['interactive'], 'models': [], 'efforts': []},
    {'id': 'fake_a', 'installed': True, 'capabilities': ['interactive'],
     'models': [{'id': 'fake-model'}], 'efforts': ['low', 'high']}]


def _app(route, scopes=('observe', 'control'), project=PROJECT, launch=None):
    launch = launch or {'launched': True, 'error': None, 'launch_seq': 1}
    session = {'id': 'ses_1', 'harness_id': 'fake_a', 'mode': 'interactive_attached',
               'state': 'OPEN', 'cwd': '/work/one', 'project_id': 'prj_1', 'version': 1,
               'launch_error': launch['error']}
    app = _StubApp({
        endpoints.get_project('prj_1'): project,
        endpoints.list_projects(): {'projects': [project]},
        endpoints.list_harnesses(): {'harnesses': HARNESSES},
        endpoints.list_accounts(): {'accounts': [
            {'id': 'acc_1', 'harness_id': 'fake_a', 'label': 'work', 'health': 'AVAILABLE'}]},
        endpoints.list_sessions(): {'sessions': [session]},
        endpoints.get_session('ses_1'): session,
        endpoints.sync(): {'client': {'name': 'x', 'origin': 'local', 'scopes': list(scopes)},
                           'core': {'instance': 'i'}, 'floor_seq': 0, 'head_seq': 0}})
    app.sent = []

    def post(path, body):
        app.sent.append((path, body))
        return {'id': 'ses_1', 'state': 'OPEN', 'launch': launch}
    app.core.post = post
    app.go(route)
    app.frame()
    return app


PAGE = {'view': 'world', 'project': 'prj_1'}
LIST = {'view': 'control', 'section': 'sessions'}


def _text(app):
    app.frame()
    return ' '.join(' '.join(x['text'] for x in app._doc.lines).split())


def _new(app):
    return next((a for a in app._doc.acts if a['label'] == 'New session'), None)


def test_the_defaults_are_sent_as_not_chosen_and_only_installed_tools_are_offered():
    app = _app(PAGE)
    said = _text(app)
    assert 'on the computer that runs Archeus' in said
    assert 'fake_a' in said and 'fake-model' in said and 'gone' not in said
    app.execute(_new(app), {})
    (path, body), = app.sent
    key = body.pop('idempotency_key')
    assert key and path == endpoints.create_session()
    assert body == {'harness_id': 'fake_a', 'cwd': '/work/one', 'launch': True,
                    'project_id': 'prj_1', 'account_id': None, 'model': None, 'effort': None}
    assert app.route['kind'] == 'session' and app.route['id'] == 'ses_1'


def test_the_choices_are_sent_from_the_sessions_list_too():
    app = _app(LIST)
    app.execute(_new(app), {'project': 'one', 'account': 'work', 'model': 'fake-model',
                            'effort': 'high'})
    body = app.sent[0][1]
    assert (body['project_id'], body['account_id'], body['model'], body['effort']) == (
        'prj_1', 'acc_1', 'fake-model', 'high')


def test_a_failed_launch_is_shown_as_failed_with_its_reason():
    app = _app(PAGE, launch={'launched': False, 'error': 'OSError: no terminal', 'launch_seq': 1})
    app.execute(_new(app), {})
    said = _text(app)
    assert 'Launch failed: OSError: no terminal' in said
    assert 'Open' not in app._doc.lines[0]['text']
    assert any(a['label'] == 'Resume' for a in app._doc.acts)
    app.go(LIST)
    row = next(x['text'] for x in (app.frame() and app._doc.lines) if 'ses_1' in x['text'])
    assert 'Launch failed' in row


def test_without_control_it_is_not_offered():
    for route in (PAGE, LIST):
        assert _new(_app(route)) is not None
        app = _app(route, scopes=('observe',))
        assert _new(app) is None
        assert 'New session' not in _text(app)


def test_a_project_without_a_folder_says_why():
    app = _app(PAGE, project=dict(PROJECT, root_paths=[]))
    act = _new(app)
    assert 'no folder' in act['disabled']
    app.press(act)
    assert app.sent == [] and app.mode is None
