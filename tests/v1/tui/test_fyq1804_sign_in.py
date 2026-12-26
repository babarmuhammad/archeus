"""The terminal app's accounts screen asks Core to open a sign-in window, by account id."""
import pytest

from archeus.cli._api import endpoints
from archeus.cli.tui.client import CoreError

from .test_add_account import _app, _text


def _account(**kw):
    return dict({'id': 'acc_1', 'harness_id': 'claude_code', 'label': 'Work', 'version': 2,
                 'auth_kind': 'subscription_oauth', 'health': 'AVAILABLE',
                 'resource_policy': None, 'usage': None, 'consumers': [], 'ledger': {}}, **kw)


def _sign_in(app):
    return [a for line in app._doc.lines for a in line['acts'] if a['label'] == 'Sign in']


def test_pressing_sign_in_sends_the_account_alone_and_shows_what_core_said():
    app = _app(accounts=[_account()],
               answer={'account_id': 'acc_1', 'text': 'A window opened. Sign in there.'})
    (act,) = _sign_in(app)
    assert (act['key'], act['scope'], act['disabled']) == ('G', 'admin', None)
    app.press(act)
    assert app.sent == [(endpoints.sign_in_account('acc_1'), {})]
    app.frame()
    assert 'A window opened. Sign in there.' in _text(app)


@pytest.mark.parametrize('kind', ['api_key', 'provider_proxy'])
def test_an_account_that_logs_in_with_a_key_offers_no_sign_in(kind):
    assert not _sign_in(_app(accounts=[_account(auth_kind=kind)]))


def test_on_another_device_the_button_is_not_offered_and_the_screen_says_why():
    app = _app(origin='paired', accounts=[_account()])
    assert not _sign_in(app)
    assert 'Sign in on the computer running Archeus' in _text(app)


def test_a_missing_login_names_the_sign_in_button():
    app = _app(accounts=[_account(health='UNAUTHENTICATED')])
    assert 'Press G to sign in, then C on its line' in _text(app)


def test_the_status_goes_at_a_new_press_and_when_the_account_changes():
    account = _account(health='UNAUTHENTICATED')
    app = _app(accounts=[account], answer={'text': 'Opening a window.'})
    app.press(_sign_in(app)[0])
    app.frame()
    assert 'Opening a window.' in _text(app)

    def refused(path, body):
        raise CoreError(409, 'conflict', {'why': 'already opening'})
    app.core.post = refused
    app.press(_sign_in(app)[0])
    app.frame()
    assert 'Opening a window.' not in _text(app)

    app.core.post = lambda path, body: {'text': 'Opening a window.'}
    app.press(_sign_in(app)[0])
    app.frame()
    assert 'Opening a window.' in _text(app)
    account['health'] = 'AVAILABLE'
    app.frame()
    account['health'] = 'UNAUTHENTICATED'          # gone for good, not only hidden
    app.frame()
    assert 'Opening a window.' not in _text(app)
