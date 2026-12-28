"""The private switch in the terminal client. Core is a stub."""
from archeus.cli._api import endpoints

from .test_fyq1778_new_session import PAGE, PROJECT, _app, _text


def _act(app, label):
    got, = [a for a in app._doc.acts if a['label'] == label]
    return got


def test_the_project_page_turns_private_on_and_off():
    app = _app(PAGE, scopes=('observe', 'control', 'admin'), project=PROJECT)
    said = _text(app)
    assert 'Private project: off.' in said and 'What was shared before stays shared' in ' '.join(said.split())
    on = _act(app, 'Make private')
    assert on['scope'] == 'admin' and not on['fields'] and not on['confirm']
    app.execute(on, {})
    path, body = app.sent.pop()
    assert path == endpoints.set_project_defaults('prj_1')
    assert body['private'] is True and body['expected_version'] == 1

    app = _app(PAGE, scopes=('observe', 'control', 'admin'), project=dict(PROJECT, private=True))
    assert 'Private project: on.' in _text(app)
    off = _act(app, 'Turn private off')
    assert off['confirm']
