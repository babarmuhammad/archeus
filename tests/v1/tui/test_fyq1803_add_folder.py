"""Adding a folder to a project in the terminal client. Core is a stub."""
from archeus.cli._api import endpoints

from .test_fyq1782_projects import ONE, _answer, _app, _key, _screen, _type


def _page(scopes=('observe', 'control', 'admin')):
    app = _app({endpoints.get_project('prj_1'): ONE,
                endpoints.sync(): {'client': {'scopes': list(scopes),
                                              'capabilities': {'step_up': 'local'}}},
                endpoints.folder_suggestions(text='/w'): _answer(['/work']),
                endpoints.folder_suggestions(text='/work/two'): _answer(exists=True)})
    app.go({'view': 'world', 'project': 'prj_1'})
    app.frame()
    return app


def test_a_folder_is_added_after_saying_what_widens():
    app = _page()
    _key(app, ('char', 'F'))
    _type(app, '/w')
    assert '/work' in _screen(app)
    _type(app, 'ork/two')
    _key(app, ('enter',))
    assert app.mode['kind'] == 'confirm' and app.sent == []
    assert 'may work in that folder too' in ' '.join(app.mode['act']['confirm'].split())
    _key(app, ('char', 'y'))
    (path, body), = app.sent
    assert path == endpoints.add_project_folder('prj_1')
    assert body == {'path': '/work/two', 'expected_version': 1,
                    'idempotency_key': body['idempotency_key']}


def test_without_admin_the_folder_cannot_be_added():
    app = _page(('observe', 'control'))
    add, = [a for a in app._doc.acts if a['label'] == 'Add a folder']
    assert add['scope'] == 'admin'
    _key(app, ('char', 'F'))
    assert app.mode is None and app.sent == []
