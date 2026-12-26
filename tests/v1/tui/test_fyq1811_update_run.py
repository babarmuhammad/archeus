"""The terminal app's tool list offers "Run its updater" where Core gave it words to confirm with."""
import pytest

from archeus.cli._api import endpoints
from archeus.cli.tui.client import CoreError

from .test_acceptance import _StubApp

SAYS = 'A terminal window opens on the computer running Archeus and runs: claude update.'
OPENED = 'Opening a window. Close it when it is done, then press Check for updates.'


def _app(origin='local', confirm=SAYS, state='update_available'):
    row = {'id': 'claude_code', 'name': 'Claude Code', 'installed': '1.0.0', 'newest': '1.1.0',
           'checked_at': None, 'state': state, 'status': 'update available',
           'command': 'claude update', 'programs': []}
    if confirm:
        row['confirm'] = confirm
    app = _StubApp({
        endpoints.list_harnesses(): {'harnesses': [
            {'id': 'claude_code', 'installed': True, 'execution': True, 'calls': True,
             'models': []}]},
        endpoints.list_updates(): {'tools': [row], 'checking': False},
        endpoints.list_accounts(): {'accounts': []},
        endpoints.list_opt_ins(): {'opt_ins': []},
        endpoints.list_route_decisions(): {'route_decisions': []},
        endpoints.list_provider_terms(): {'provider_terms': []},
        endpoints.attention_items(): {'items': [], 'count': 0},
        endpoints.digest(): {'groups': []},
        endpoints.sync(): {'client': {'origin': origin, 'scopes': ['observe', 'control', 'admin'],
                                      'capabilities': {'step_up': 'local'}}}})
    app.sent = []
    app.core.post = lambda path, body: app.sent.append((path, body)) or {'text': OPENED}
    app.go({'view': 'control', 'section': 'resources'})
    app.frame()
    return app


def _acts(app, label):
    return [a for line in app._doc.lines for a in line['acts'] if a['label'] == label]


def _text(app):
    return ' '.join(' '.join(x['text'] for x in app._doc.lines).split())


def test_the_updater_asks_first_in_core_s_words_and_then_sends_the_tool_alone():
    app = _app()
    (act,) = _acts(app, 'Run its updater')
    assert (act['key'], act['scope'], act['confirm']) == ('U', 'admin', SAYS)
    app.press(act)
    assert app.sent == []
    app.handle(('char', 'y'))
    assert app.sent == [(endpoints.run_update('claude_code'), {})]
    app.frame()
    assert OPENED in _text(app)
    app.press(_acts(app, 'Check for updates')[0])
    assert app.sent[-1][0] == endpoints.check_updates()


def test_a_refusal_takes_the_earlier_words_away():
    app = _app()
    app.ui['updating'] = {'claude_code': OPENED}

    def refused(path, body):
        raise CoreError(409, 'conflict', {'why': 'already opening'})
    app.core.post = refused
    app.press(_acts(app, 'Run its updater')[0])
    app.handle(('char', 'y'))
    app.frame()
    assert OPENED not in _text(app)


@pytest.mark.parametrize('origin,confirm', [('local', None), ('paired', SAYS)])
def test_no_button_without_a_known_update_or_from_another_device(origin, confirm):
    app = _app(origin, confirm)
    assert not _acts(app, 'Run its updater')
    assert ('Run its updater on the computer running Archeus' in _text(app)) is bool(confirm)


@pytest.mark.parametrize('origin', ['local', 'paired'])
def test_a_tool_archeus_does_not_check_offers_to_run_its_updater(origin):
    app = _app(origin, state='no_check')
    if origin == 'paired':
        assert 'Run its updater on the computer running Archeus' in _text(app)
    else:
        assert [a['key'] for a in _acts(app, 'Run its updater')] == ['U']
