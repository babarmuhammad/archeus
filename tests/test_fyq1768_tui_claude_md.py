"""pv20-fyq1768: the TUI shows the CLAUDE.md section the SPA gained, and restores from it."""
from archeus.cli._api import endpoints
from archeus.cli.tui import app as A
from archeus.cli.tui.view import Style

VID = '0' * 20 + '-' + 'a' * 64


class _Core:
    def __init__(self):
        self.sent = []
        got = {'exists': True, 'hash': 'h1', 'size': 9, 'text': '# mine\nkeep it\x1b[2J',
               'parts': [{'block': None, 'text': '# mine\nkeep it\x1b[2J', 'tokens': 4}],
               'imports': [],
               'versions': [{'id': VID, 'at': '2026-01-02T00:00:00Z', 'size': 1234}]}
        self.answers = {endpoints.sync(): {'client': {'scopes': ['observe', 'admin']},
                                           'head_seq': 1, 'floor_seq': 1},
                        endpoints.attention_items(): {'count': 0, 'items': []},
                        endpoints.list_missions(): {'missions': []},
                        endpoints.list_accounts(): {'accounts': [
                            {'id': 'acc_1', 'label': 'Mine', 'harness_id': 'claude_code'},
                            {'id': 'acc_2', 'label': 'Other', 'harness_id': 'codex'}]},
                        endpoints.get_claude_md('acc_1'): got}

    def get(self, path):
        return self.answers.get(path), 5


def test_the_file_and_its_versions_show_and_restore_names_what_it_was_based_on():
    app = A.App(_Core(), Style(False, 'dark', False), size=lambda: (200, 300), stream=False)
    app.signal('stream_open')
    app.go({'view': 'control', 'section': 'instructions'})
    text = '\n'.join(app.frame())
    assert 'Mine' in text and 'keep it' in text and '\x1b' not in text
    assert '1,234 bytes' in text and 'Other' not in text


def test_restore_asks_first_and_sends_the_version_and_the_hash_it_saw():
    core = _Core()
    core.post = lambda path, body: core.sent.append((path, body)) or {}
    app = A.App(core, Style(False, 'dark', False), size=lambda: (200, 300), stream=False)
    app.signal('stream_open')
    app.go({'view': 'control', 'section': 'instructions'})
    app.frame()
    app.press(next(a for x in app._doc.lines for a in x['acts'] if a['label'] == 'Restore'))
    assert not core.sent                    # asked first
    app.handle(('char', 'y'))
    ((path, body),) = core.sent
    assert path == endpoints.restore_claude_md('acc_1')
    assert (body['base_hash'], body['version']) == ('h1', VID)
