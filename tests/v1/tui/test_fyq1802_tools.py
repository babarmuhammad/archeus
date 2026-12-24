"""fyq1802: Control > Resources on the terminal says, per tool, whether Archeus can use it.
The rule itself is held to the app's by the shared parity cases."""

from archeus.cli._api import endpoints

from .test_acceptance import _StubApp

HARNESS = {'id': 'claude_code', 'installed': True, 'execution': True, 'calls': True,
           'capabilities': ['headless', 'interactive'], 'models': [], 'breaker': None}
ROWS = [{'id': 'claude_code', 'name': 'Claude Code', 'programs': ['claude.exe', 'claude'],
         'installed': '2.0.0', 'newest': None, 'checked_at': None, 'state': 'not_checked',
         'status': 'not checked yet', 'command': None},
        {'id': 'codex', 'name': 'Codex', 'programs': ['codex'], 'installed': None,
         'newest': None, 'checked_at': None, 'state': 'not_installed',
         'status': 'not installed', 'command': None}]


def _said(scopes, accounts=()):
    app = _StubApp({
        endpoints.list_harnesses(): {'harnesses': [HARNESS]},
        endpoints.list_updates(): {'tools': ROWS, 'checking': False},
        endpoints.list_accounts(): {'accounts': list(accounts)},
        endpoints.list_provider_terms(): {'provider_terms': [
            {'id': 'claude_code', 'headless': 'permitted', 'rotation': 'unknown'}]},
        endpoints.sync(): {'client': {'name': 'x', 'origin': 'local', 'scopes': scopes},
                           'core': {'instance': 'i'}, 'floor_seq': 0, 'head_seq': 0}})
    app.go({'view': 'control', 'section': 'resources'})
    app.frame()
    return app, ' '.join(' '.join(x['text'] for x in app._doc.lines).split())


def test_the_terminal_says_what_is_missing_and_what_to_do():
    _, said = _said(['observe', 'control', 'admin'])
    for words in ('Can Archeus use it?', 'Claude Code', 'Usable with limits',
                  'No account is added', 'Add an account', 'not checked yet',
                  'Codex', 'Not usable', 'looked for: codex'):
        assert words in said, words


def test_an_observe_only_terminal_reads_the_same_and_is_offered_nothing_new():
    app, said = _said(['observe'], [{
        'id': 'acc_1', 'label': 'Work', 'harness_id': 'claude_code', 'health': 'AVAILABLE',
        'auth_kind': 'subscription_oauth', 'resource_policy': None}])
    assert 'Work: Available, no resource rules' in said
    assert 'Usable with limits' in said
