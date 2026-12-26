"""Hiding a project and folder suggestions in the terminal client. Core is a stub."""
from archeus.cli._api import endpoints

from .test_acceptance import _StubApp

ONE = {'id': 'prj_1', 'name': 'alpha', 'root_paths': ['/work/one'], 'repositories': [],
       'version': 1, 'hidden_at': None}
TWO = dict(ONE, id='prj_2', name='bravo', hidden_at='2026-01-01T00:00:00+00:00')


def _answer(dirs=(), reason=None, exists=False):
    return {'dirs': list(dirs), 'more': 0, 'exists': exists, 'reason': reason, 'cut': False}


def _app(extra=None):
    app = _StubApp({
        endpoints.list_projects(): {'projects': [ONE, TWO]},
        endpoints.get_project('prj_2'): TWO,
        endpoints.list_harnesses(): {'harnesses': []},
        endpoints.list_accounts(): {'accounts': []},
        endpoints.folder_suggestions(text=''): _answer(['/home/x']),
        endpoints.folder_suggestions(text='/w'): _answer(['/work', '/www']),
        endpoints.folder_suggestions(text='/work/'): _answer(['/work/one'], exists=True),
        endpoints.folder_suggestions(text='/work'): _answer(['/work'], exists=True),
        endpoints.sync(): {'client': {'scopes': ['observe', 'control', 'admin'],
                                      'capabilities': {'step_up': 'local'}}},
        **(extra or {})})
    app.sent = []

    def post(path, body):
        app.sent.append((path, body))
        return {'project': ONE} if path == endpoints.create_project() else ONE
    app.core.post = post
    app.go({'view': 'world'})
    app.frame()
    return app


def _screen(app):
    return '\n'.join(app.frame())


def _text(app):
    app.frame()
    return ' '.join(' '.join(x['text'] for x in app._doc.lines).split())


def _key(app, *events):
    for e in events:
        app.handle(e)
        app.frame()


def _type(app, text):
    _key(app, *[('char', c) for c in text])


def test_a_hidden_project_leaves_the_list_and_the_palette_and_comes_back():
    app = _app()
    assert 'alpha' in _text(app) and 'bravo' not in _text(app)
    assert not [h for h, _t in app.hits('bravo') if h.startswith('Project: ')]
    _key(app, ('char', 'h'))
    said = _text(app)
    assert 'bravo' in said and '(hidden)' in said
    app.go({'view': 'world', 'project': 'prj_2'})
    again, = [a for a in (app.frame(), app._doc.acts)[1] if a['label'] == 'Show again']
    app.execute(again, {})
    assert app.sent == [(endpoints.hide_project('prj_2'),
                         {'hidden': False, 'idempotency_key': app.sent[0][1]['idempotency_key']})]


def test_hiding_says_what_it_does_not_change():
    app = _app({endpoints.get_project('prj_1'): ONE})
    app.go({'view': 'world', 'project': 'prj_1'})
    app.frame()
    hide, = [a for a in app._doc.acts if a['label'] == 'Hide project']
    assert 'needs you is still shown' in hide['confirm']


def test_the_folder_field_suggests_and_is_worked_by_the_keyboard():
    app = _app()
    _key(app, ('char', 'N'))
    _type(app, 'n')
    _key(app, ('enter',))
    assert '/home/x' in _screen(app)
    _type(app, '/w')
    assert '/work' in _screen(app) and '/www' in _screen(app)
    assert 'Not a folder' in _screen(app)
    _key(app, ('down',), ('down',), ('esc',))
    assert app.mode['buf'] == '/w'              # Esc drops the choice, the form stays
    _key(app, ('down',), ('enter',))
    assert app.mode['buf'] == '/work/'          # Enter takes the choice and stays
    assert '/work/one' in _screen(app) and 'Not a folder' not in _screen(app)
    _key(app, ('back',), ('tab',))
    assert app.mode['buf'] == '/work/'          # Tab completes the first one
    _key(app, ('enter',))
    assert app.mode is None
    assert app.sent[0][1]['root_paths'] == ['/work/']


def test_a_refused_folder_says_why():
    app = _app({endpoints.folder_suggestions(text='//'): _answer(reason='Not looked into.')})
    _key(app, ('char', 'N'))
    _type(app, 'n')
    _key(app, ('enter',))
    _type(app, '//')
    assert 'Not looked into.' in _screen(app)
