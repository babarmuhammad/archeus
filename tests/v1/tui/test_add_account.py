"""The TUI's accounts screen adds an account through the one route, says what the
login check found, and checks a failed login again."""
import pytest

from archeus.cli._api import endpoints
from archeus.cli.tui import present as P

from .test_acceptance import _StubApp


def _app(origin='local', accounts=(), answer=None):
    app = _StubApp({
        endpoints.list_harnesses(): {'harnesses': [
            {'id': i, 'installed': True, 'execution': True, 'calls': True, 'models': []}
            for i in ('claude_code', 'pi')]},
        endpoints.list_accounts(): {'accounts': list(accounts)},
        endpoints.list_opt_ins(): {'opt_ins': []},
        endpoints.list_route_decisions(): {'route_decisions': []},
        endpoints.attention_items(): {'items': [], 'count': 0},
        endpoints.digest(): {'groups': []},
        endpoints.sync(): {'client': {'origin': origin, 'scopes': ['observe', 'admin'],
                                      'capabilities': {'step_up': 'local'}}}})
    app.sent = []
    app.core.post = lambda path, body: app.sent.append((path, body)) or dict(answer or {})
    app.go({'view': 'control', 'section': 'resources'})
    app.frame()
    return app


def _act(app, label):
    return next(a for x in app._doc.lines for a in x['acts'] if a['label'] == label) \
        if label != 'Add account' else next(a for a in app._doc.acts if a['label'] == label)


def _text(app):
    return ' '.join(' '.join(x['text'] for x in app._doc.lines).split())


def _fill(app, *answers):
    app.press(_act(app, 'Add account'))
    for answer in answers:
        for c in answer:
            app.handle(('char', c))
        app.handle(('enter',))


def test_an_empty_screen_leads_to_adding_an_account():
    app = _app()
    assert 'No account registered. Press A to add one' in _text(app)
    assert _act(app, 'Add account')['disabled'] is None


def test_a_blank_login_folder_is_the_default_and_the_login_steps_are_shown():
    app = _app(answer={'health': 'UNAUTHENTICATED'})
    _fill(app, 'claude_code', 'Work', '', '')
    ((path, body),) = app.sent
    assert path == endpoints.register_account()
    assert body == {'harness_id': 'claude_code', 'label': 'Work', 'home_ref': None,
                    'auth_kind': 'subscription_oauth', 'idempotency_key': body['idempotency_key']}
    app.frame()
    assert 'no login was found' in _text(app) and '/login' in _text(app)


@pytest.mark.parametrize('answers', [('codex', 'x', '', ''), ('pi', 'x', '', ''),
                                     ('claude_code', 'x', '', 'relative/dir')])
def test_what_core_would_keep_as_a_dead_account_is_not_sent(answers):
    app = _app()
    _fill(app, *answers)
    assert app.sent == [] and app.status[2]


def test_a_paired_client_is_told_why_it_cannot_add_one():
    assert 'computer running Archeus' in _act(_app(origin='paired'), 'Add account')['disabled']


def test_an_account_with_no_login_offers_to_check_again():
    app = _app(accounts=[{
        'id': 'acc_1', 'harness_id': 'claude_code', 'label': 'Work', 'version': 2,
        'auth_kind': 'subscription_oauth', 'health': 'UNAUTHENTICATED', 'resource_policy': None,
        'usage': None, 'consumers': [], 'ledger': {}}], answer={'health': 'AVAILABLE'})
    app.press(_act(app, 'Check login again'))
    ((path, body),) = app.sent
    assert path == endpoints.set_account_state('acc_1')
    assert body['enabled'] is True and body['expected_version'] == 2


def test_a_check_that_still_finds_nothing_says_so_and_keeps_the_login_steps():
    row = {'id': 'acc_1', 'harness_id': 'claude_code', 'label': 'Work', 'version': 2,
           'auth_kind': 'subscription_oauth', 'health': 'UNAUTHENTICATED',
           'resource_policy': None, 'usage': None, 'consumers': [], 'ledger': {}}
    app = _app(accounts=[row], answer={'id': 'acc_1', 'health': 'UNAUTHENTICATED'})
    _fill(app, 'claude_code', 'Work', '', '/srv/work')
    app.frame()
    app.press(_act(app, 'Check login again'))
    app.frame()
    assert 'still no login found' in _text(app) and "CLAUDE_CONFIG_DIR='/srv/work'" in _text(app)


def test_the_login_steps_name_the_variable_the_harness_reads():
    from claude_sessions import harnesses
    assert {h: v['env'] for h, v in P._LOGINS.items()} == {
        'claude_code': harnesses.descriptor('claude')['home_env'],
        'pi': harnesses.descriptor('pi')['home_env']}
