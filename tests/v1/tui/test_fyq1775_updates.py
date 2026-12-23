"""P22-42: Control > About on the terminal lists each tool's versions and starts
the one update check."""

from archeus.cli._api import endpoints

from .test_acceptance import _StubApp

TOOLS = [
    {'id': 'archeus', 'name': 'Archeus', 'installed': '2.2.0', 'newest': '2.9.0',
     'checked_at': '2026-12-23T09:00:00Z', 'state': 'update_available',
     'status': 'update available', 'command': 'pipx upgrade archeus'},
    {'id': 'codex', 'name': 'Codex', 'installed': None, 'newest': None, 'checked_at': None,
     'state': 'not_installed', 'status': 'not installed', 'command': None}]


def _app(scopes):
    app = _StubApp({
        endpoints.list_updates(): {'tools': TOOLS, 'checking': False},
        endpoints.sync(): {'client': {'name': 'x', 'origin': 'local', 'scopes': scopes},
                           'core': {'instance': 'i'}, 'floor_seq': 0, 'head_seq': 0}})
    app.sent = []
    app.core.post = lambda path, body: app.sent.append((path, body)) or {}
    app.go({'view': 'control', 'section': 'about'})
    app.frame()
    return app


def _text(app):
    return ' '.join(' '.join(x['text'] for x in app._doc.lines).split())


def test_the_terminal_lists_versions_and_starts_a_check():
    app = _app(['observe', 'control'])
    said = _text(app)
    assert 'Installed tools and updates' in said
    for words in ('Archeus', '2.2.0', '2.9.0', 'update available', 'pipx upgrade archeus',
                  'Codex', 'not installed'):
        assert words in said, words
    act = next(a for a in app._doc.acts if a['label'] == 'Check for updates')
    app.press(act)
    assert app.sent == [(endpoints.check_updates(), {})]


def test_an_observe_only_terminal_cannot_start_a_check():
    app = _app(['observe'])
    app.press(next(a for a in app._doc.acts if a['label'] == 'Check for updates'))
    assert app.sent == []
