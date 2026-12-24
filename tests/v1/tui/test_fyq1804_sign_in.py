"""The terminal app's accounts screen asks Core to open a sign-in window, by account id."""
import pytest

from archeus.cli._api import endpoints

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
