"""Removing a folder and choosing the first one in the terminal client. Core is a stub."""
from archeus.cli._api import endpoints

from .test_fyq1782_projects import ONE, _app, _key, _screen

TWO = dict(ONE, root_paths=['/work/one', '/work/two'])


def _page(scopes=('observe', 'control', 'admin')):
    app = _app({endpoints.get_project('prj_1'): TWO,
                endpoints.sync(): {'client': {'scopes': list(scopes),
                                              'capabilities': {'step_up': 'local'}}}})
    app.go({'view': 'world', 'project': 'prj_1'})
    app.frame()
    return app


def _press(app, label):
    line, = [i for i, x in enumerate(app._doc.lines) if '/work/two' in x['text'] and x['acts']]
    act, = [a for a in app._doc.lines[line]['acts'] if a['label'] == label]
    return act


def test_each_other_folder_offers_both_and_says_what_changes():
    app = _page()
    said = ' '.join(_screen(app).split())
    assert 'new missions run in the first folder' in said
    remove, first = _press(app, 'Remove folder'), _press(app, 'Make this the first folder')
    assert 'Nothing on disk is touched' in remove['confirm']
    assert 'running session is not stopped' in remove['confirm']
    assert 'instructions are the ones read' in first['confirm']
    assert 'running session is not stopped' in first['confirm']
    for act, path in ((remove, endpoints.remove_project_folder('prj_1')),
                      (first, endpoints.set_first_project_folder('prj_1'))):
        assert act['scope'] == 'admin'
        act['run']('k', {})
        assert app.sent[-1] == (path, {'path': '/work/two', 'expected_version': 1,
                                       'idempotency_key': 'k'})
    assert not {'M', 'X'} & {a['key'] for a in app._doc.acts}   # no key means two things
