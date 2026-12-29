"""fyq1773: the TUI's project page shows the project's CLAUDE.md by part and restores from it."""
from archeus.cli._api import endpoints
from archeus.cli.tui import app as A
from archeus.cli.tui.view import Style

VID = '0' * 20 + '-' + 'a' * 64


class _Core:
    def __init__(self, scopes):
        self.sent, self.asked = [], []
        got = {'exists': True, 'hash': 'h1', 'size': 9, 'text': '# mine\x1b[2J\nTOOL ROW\n',
               'parts': [{'block': None, 'text': '# mine\x1b[2J\n', 'tokens': 3},
                         {'block': 'AUTOGEN', 'text': 'TOOL ROW\n', 'tokens': 1200}],
               'imports': ['docs/a.md'],
               'versions': [{'id': VID, 'at': '2026-01-02T00:00:00Z', 'size': 1234}]}
        self.answers = {endpoints.sync(): {'client': {'scopes': scopes},
                                           'head_seq': 1, 'floor_seq': 1},
                        endpoints.attention_items(): {'count': 0, 'items': []},
                        endpoints.list_missions(): {'missions': []},
                        endpoints.get_project('prj_1'): {'id': 'prj_1', 'name': 'Mine',
                                                         'root_paths': ['r'], 'repositories': []},
                        endpoints.get_project_claude_md('prj_1'): got}

    def get(self, path):
        self.asked.append(path)
        return self.answers.get(path), 5


def _app(core):
    app = A.App(core, Style(False, 'dark', False), size=lambda: (200, 300), stream=False)
    app.signal('stream_open')
    app.go({'view': 'world', 'project': 'prj_1'})
    return app, '\n'.join(app.frame())


def test_the_project_page_shows_the_parts_their_cost_and_restores():
    core = _Core(['observe', 'admin'])
    core.post = lambda path, body: core.sent.append((path, body)) or {}
    app, text = _app(core)
    assert 'about 1,203 tokens' in text and 'your text' in text and 'AUTOGEN' in text
    assert 'TOOL ROW' in text and '\x1b' not in text
    assert 'uncommitted change' in text and 'docs/a.md' in text and '1,234 bytes' in text
    core.answers[endpoints.get_project_claude_md('prj_1', version=VID)] = {
        'version': {'id': VID, 'text': 'as it was'}}
    app.press(next(a for x in app._doc.lines for a in x['acts'] if a['label'] == 'View'))
    assert 'as it was' in '\n'.join(app.frame())
    app.press(next(a for x in app._doc.lines for a in x['acts'] if a['label'] == 'Restore'))
    assert not core.sent
    app.handle(('char', 'y'))
    ((path, body),) = core.sent
    assert path == endpoints.restore_project_claude_md('prj_1')
    assert (body['base_hash'], body['version']) == ('h1', VID)


def test_without_admin_the_file_is_not_asked_for():
    core = _Core(['observe'])
    _, text = _app(core)
    assert 'CLAUDE.md' in text and 'admin' in text
    assert endpoints.get_project_claude_md('prj_1') not in core.asked
