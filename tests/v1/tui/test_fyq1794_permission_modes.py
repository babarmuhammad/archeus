"""Permission modes and presets in the terminal client. Core is a stub: nothing is launched."""
import pytest

from archeus.cli._api import endpoints
from archeus.cli.tui.screens import CoreError

from .test_acceptance import press
from .test_fyq1778_new_session import HARNESSES, PAGE, PROJECT, _app, _new, _text

MODES = [{'id': 'account', 'name': 'the account’s own', 'meaning': 'as it is set', 'not_for': []},
         {'id': 'default', 'name': 'manual', 'meaning': 'asks first', 'not_for': []},
         {'id': 'plan', 'name': 'plan', 'meaning': 'read-only until you approve', 'not_for': []},
         {'id': 'auto', 'name': 'auto', 'meaning': 'a classifier reviews',
          'not_for': ['fake-model']}]
PRESETS = [{'name': 'Recommended', 'meaning': 'everyday', 'model': 'fake-model',
            'effort': 'high'}]
WITH = [dict(h, permission_modes=MODES, presets=PRESETS) if h['id'] == 'fake_a' else h
        for h in HARNESSES]


@pytest.fixture(autouse=True)
def _offers():
    saved = list(HARNESSES)
    HARNESSES[:] = WITH
    yield
    HARNESSES[:] = saved


def test_the_modes_and_presets_core_offers_are_shown_and_sent():
    app = _app(PAGE)
    said = _text(app)
    assert 'read-only until you approve' in said and 'auto does not work with fake-model' in said
    assert 'Recommended: fake-model, high' in said
    names = [n for n, _l, _r in _new(app)['fields']]
    assert 'mode' in names and names.index('preset') < names.index('model')
    app.execute(_new(app), {'mode': 'plan', 'preset': 'recommended'})
    body = app.sent.pop()[1]
    assert (body['permission_mode'], body['model'], body['effort']) == (
        'plan', 'fake-model', 'high')
    app.execute(_new(app), {'preset': 'Recommended', 'effort': 'low'})
    body = app.sent.pop()[1]
    assert (body['permission_mode'], body['model'], body['effort']) == (None, 'fake-model', 'low')
    with pytest.raises(CoreError):
        _new(app)['run']('k', {'preset': 'nope'})
    assert app.sent == []


def test_the_projects_mode_is_taken_and_a_dash_leaves_it():
    now = {'harness_id': 'fake_a', 'permission_mode': 'plan'}
    app = _app(PAGE, project=dict(PROJECT, session_defaults=now, session_defaults_now=now))
    app.execute(_new(app), {})
    assert app.sent.pop()[1]['permission_mode'] == 'plan'
    app.execute(_new(app), {'mode': '-'})
    assert app.sent.pop()[1]['permission_mode'] is None


def test_a_mode_is_said_by_its_name_and_may_be_typed_by_it():
    saved = {'harness_id': 'fake_a', 'permission_mode': 'default'}
    app = _app(PAGE, scopes=('observe', 'control', 'admin'),
               project=dict(PROJECT, session_defaults=saved, session_defaults_now=saved))
    assert 'mode manual' in _text(app)
    app.execute(_new(app), {'mode': 'Manual'})
    assert app.sent.pop()[1]['permission_mode'] == 'default'
    save, = [a for a in app._doc.acts if a['label'] == 'Set defaults']
    app.execute(save, {'mode': 'manual'})
    assert app.sent.pop()[1]['session_defaults']['permission_mode'] == 'default'


def test_without_modes_no_field_is_shown():
    HARNESSES[:] = [dict(h, permission_modes=[], presets=[]) for h in WITH]
    app = _app(PAGE)
    names = [n for n, _l, _r in _new(app)['fields']]
    assert 'mode' not in names and 'preset' not in names
    app.execute(_new(app), {})
    assert 'permission_mode' not in app.sent.pop()[1]


def test_a_session_says_its_mode_and_resume_can_pick_another():
    app = _app(PAGE)
    app.open('session', 'ses_1')
    said = _text(app)
    assert 'Permissions: the account’s own' in said
    press(app, 'P')                 # the key is free on a session's page
    assert app.mode['kind'] == 'prompt'
    press(app, *'plan', 'enter')
    path, body = app.sent.pop()
    assert path == endpoints.resume_session('ses_1') and body['permission_mode'] == 'plan'
    off, = [a for a in app._doc.acts if a['label'] == 'Hand off']
    app.execute(off, {'harness': 'fake_a', 'mode': 'auto'})
    assert app.sent.pop()[1]['permission_mode'] == 'auto'
