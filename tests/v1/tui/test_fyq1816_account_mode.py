"""The terminal client offers manual and plan right in Core's refusal (owner Q502). Core is a
stub: nothing is launched."""
import pytest

from archeus.cli._api import endpoints
from archeus.cli.tui.screens import CoreError

from .test_acceptance import press
from .test_fyq1778_new_session import HARNESSES, PAGE, _app, _text
from .test_fyq1794_permission_modes import WITH

WHY = 'Archeus cannot tell that the account’s own permission mode asks first'


@pytest.fixture(autouse=True)
def _offers():
    saved = list(HARNESSES)
    HARNESSES[:] = WITH
    yield
    HARNESSES[:] = saved


def _refusing(pick=('default', 'plan')):
    app = _app(PAGE)

    def post(path, body):
        app.sent.append((path, body))
        if body.get('permission_mode') not in ('default', 'plan'):
            raise CoreError(403, 'not_permitted', {'why': WHY, **({'pick': list(pick)}
                                                                 if pick else {})})
        return {'id': 'ses_1', 'state': 'OPEN'}
    app.core.post = post
    app.open('session', 'ses_1')
    _text(app)
    return app


def _act(app, label):
    _text(app)
    return next((a for a in app._doc.acts if a['label'] == label), None)


@pytest.mark.parametrize('pressed,label,path,typed', [
    ('Resume', 'Resume in', endpoints.resume_session('ses_1'), {}),
    ('Hand off', 'Hand off in', endpoints.handoff_session('ses_1'),
     {'harness': 'fake_a', 'account': 'acc_1', 'reason': 'try it'})])
def test_the_refusal_offers_the_modes_and_sends_the_same_again(pressed, label, path, typed):
    app = _refusing()
    assert _act(app, label + ' manual') is None
    app.execute(_act(app, pressed), typed)
    (_p, first), = app.sent
    offered = _act(app, label + ' manual')
    assert offered and _act(app, label + ' plan')
    keys = [a['key'] for a in app._doc.acts]
    assert len(keys) == len(set(keys)), keys
    app.execute(offered, {})
    again_path, again = app.sent[-1]
    assert again_path == path and again['permission_mode'] == 'default'
    assert again['idempotency_key'] == again['request_id'] != first['request_id']
    same = {k: v for k, v in first.items()
            if k not in ('request_id', 'idempotency_key', 'permission_mode')}
    assert same == {k: v for k, v in again.items()
                    if k not in ('request_id', 'idempotency_key', 'permission_mode')}
    assert _act(app, label + ' manual') is None          # it went through: nothing to offer


@pytest.mark.parametrize('tab', ['overview', 'brief', 'transcript'])
def test_the_offered_keys_are_pressed_and_shadow_nothing(tab):
    app = _refusing()
    app.open('session', 'ses_1', tab) if tab != 'overview' else None
    for key, mode in (('M', 'default'), ('O', 'plan')):
        _text(app)
        press(app, 'R')
        _text(app)
        press(app, key)
        assert app.sent[-1][1].get('permission_mode') == mode, (tab, key, app.sent[-1])


def test_a_refusal_without_modes_offers_none():
    app = _refusing(pick=())
    app.execute(_act(app, 'Resume'), {})
    assert _act(app, 'Resume in manual') is None
