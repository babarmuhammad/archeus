"""fyq1796: the terminal project page says which CLAUDE.md files a session there loads."""
from archeus.cli._api import endpoints
from archeus.cli.tui import app as A
from archeus.cli.tui.view import Style


def entry(kind, path, **kw):
    return dict({'kind': kind, 'account': None, 'path': path, 'editable': False, 'exists': True,
                 'size': 1234, 'tokens': 300, 'unread': None, 'imports': [],
                 'more_imports': 0}, **kw)


LOADED = {
    'files': [
        entry('account', 'its home/CLAUDE.md', account='mine', exists=False, size=None,
              tokens=None),
        entry('parent', '/far/CLAUDE.md', exists=False, size=None, tokens=None),
        entry('parent', '/near/CLAUDE.md', imports=[
            {'name': 'a.md', 'exists': True}, {'name': 'b.md', 'exists': False},
            {'name': '/etc/c\x1b[2J.md', 'exists': None}], more_imports=4),
        entry('project', '/near/repo/CLAUDE.md', editable=True),
        entry('local', '/near/repo/CLAUDE.local.md', exists=None, size=None, tokens=None,
              unread='link'),
        entry('agents', '/near/repo/AGENTS.md', claude_reads=False)],
    'more_files': 3, 'cut': True, 'tokens': 600, 'per_account': True,
    'limits': {'files': 100, 'imports': 30, 'seconds': 2.0}}


class _Core:
    def __init__(self, scopes):
        self.asked = []
        self.answers = {endpoints.sync(): {'client': {'scopes': scopes},
                                           'head_seq': 1, 'floor_seq': 1},
                        endpoints.attention_items(): {'count': 0, 'items': []},
                        endpoints.list_missions(): {'missions': []},
                        endpoints.get_project('prj_1'): {'id': 'prj_1', 'name': 'Mine',
                                                         'root_paths': ['r'], 'repositories': []},
                        endpoints.get_loaded_claude_md('prj_1'): LOADED}

    def get(self, path):
        self.asked.append(path)
        return self.answers.get(path), 5


def _page(scopes):
    core = _Core(scopes)
    app = A.App(core, Style(False, 'dark', False), size=lambda: (200, 300), stream=False)
    app.signal('stream_open')
    app.go({'view': 'world', 'project': 'prj_1'})
    return core, '\n'.join(app.frame())


def test_the_list_says_each_file_its_imports_and_what_was_left_out():
    _, text = _page(['observe', 'admin'])
    text = ' '.join(text.split())      # hints wrap
    for said in ('What Claude Code loads here', 'Account file \u00b7 mine', 'not there',
                 'Parent folder', '/near/CLAUDE.md', '1,234 bytes \u00b7 about 300 tokens',
                 'imports a.md: there', 'imports b.md: missing', 'not looked at',
                 'and 4 more imports', 'shown below; edit it in the app',
                 'a link or junction: not followed',
                 '1 more places in parent folders have no file.', 'About 600 tokens',
                 'plus the account file', 'imports are not counted',
                 '3 parent-folder places past the limit of 100', 'The time limit ran out',
                 'AGENTS.md /near/repo/AGENTS.md', 'does not read it unless a CLAUDE.md imports',
                 'Codex and pi', '.claude/rules', 'At most 100 files, 30 imports'):
        assert said in text, said
    assert '/far/CLAUDE.md' not in text and '\x1b' not in text
    assert 'No Claude Code account' not in text


def test_without_admin_the_list_is_not_asked_for():
    core, _ = _page(['observe'])
    assert endpoints.get_loaded_claude_md('prj_1') not in core.asked
