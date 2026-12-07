"""fyq1140 (P24): guard rules left by the P24 review (fyq1129 S2, N1, N3).

Payloads are fed to guard_hook.main() with the pattern the hooks.TEMPLATES entry writes.
Nothing is executed: the guard only matches text.
"""

import io
import json
import re
from types import SimpleNamespace

import pytest

from claude_sessions import guard_hook, hooks


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    home = tmp_path / 'home'
    home.mkdir()
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('USERPROFILE', str(home))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude'))
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus'))


@pytest.fixture
def streams(monkeypatch):
    s = SimpleNamespace(argv=[], stdin=io.StringIO(''), stdout=io.StringIO(),
                        stderr=io.StringIO())
    monkeypatch.setattr(guard_hook, 'sys', s)
    return s


def _pattern(template, field):
    for h in hooks.TEMPLATES[template]['entry']['hooks']:
        m = re.search(r' (command|file_path|path) "([^"]*)"', h['command'])
        if m and m.group(1) == field:
            return m.group(2)
    raise AssertionError('no %s hook in template %s' % (field, template))


def _guard(streams, template, field, payload):
    streams.argv = ['guard_hook.py', field, _pattern(template, field), 'blocked']
    streams.stdin = io.TextIOWrapper(io.BytesIO(json.dumps(payload).encode('utf-8')),
                                     encoding='utf-8')
    return guard_hook.main()


# ── S2: the Grep tool reaches protect-env-read through its own path field ────

def test_protect_env_read_matcher_includes_grep():
    entry = hooks.TEMPLATES['protect-env-read']['entry']
    assert 'Grep' in entry['matcher'].split('|')


@pytest.mark.parametrize('path', ['D:/proj/.env', 'config/.env.local', '.env'])
def test_grep_over_a_dotenv_path_is_refused(streams, path):
    payload = {'tool_name': 'Grep', 'tool_input': {'pattern': 'KEY', 'path': path}}
    assert _guard(streams, 'protect-env-read', 'path', payload) == 2


@pytest.mark.parametrize('tool_input', [
    {'pattern': 'TODO', 'path': 'src'},
    {'pattern': 'TODO'},                    # no path: searches the working folder
    {'pattern': 'KEY', 'path': 'D:/proj/environment'},
])
def test_ordinary_grep_stays_allowed(streams, tool_input):
    payload = {'tool_name': 'Grep', 'tool_input': tool_input}
    assert _guard(streams, 'protect-env-read', 'path', payload) == 0


# ── N1: secret file names shared by the file and the shell write hooks ───────

@pytest.mark.parametrize('name', ['cert.p12', '.npmrc', '.netrc', 'store.jks', 'app.keystore'])
def test_protect_secret_write_file_hook_names_more_secret_files(streams, name):
    payload = {'tool_name': 'Write', 'tool_input': {'file_path': name, 'content': 'x'}}
    assert _guard(streams, 'protect-secret-write', 'file_path', payload) == 2


@pytest.mark.parametrize('name', ['cert.p12', '.npmrc', '.netrc'])
def test_protect_secret_write_shell_hook_names_more_secret_files(streams, name):
    payload = {'tool_name': 'Bash', 'tool_input': {'command': 'echo x > ' + name}}
    assert _guard(streams, 'protect-secret-write', 'command', payload) == 2


# ── N3: a failure while reading the input decides inside the guard ──────────

def test_unknown_tool_with_unreadable_input_is_allowed_without_traceback(streams, monkeypatch):
    def _boom(value):
        raise RecursionError('too deep')
    monkeypatch.setattr(guard_hook, '_flat', _boom)
    payload = {'tool_input': {'command': 'git status'}}
    streams.argv = ['guard_hook.py', 'command', 'x', 'blocked']
    streams.stdin = io.TextIOWrapper(io.BytesIO(json.dumps(payload).encode('utf-8')),
                                     encoding='utf-8')
    assert guard_hook.main() == 0


# ── ordinary calls that must stay allowed ────────────────────────────────────

@pytest.mark.parametrize('template, field, payload', [
    ('protect-secret-write', 'file_path',
     {'tool_name': 'Write', 'tool_input': {'file_path': 'notes.md', 'content': 'x'}}),
    ('protect-secret-write', 'file_path',
     {'tool_name': 'Write', 'tool_input': {'file_path': 'notes.md',
                                           'content': {'a': [{'b': [1, {'c': 'd'}]}]}}}),
    ('block-sudo', 'command',
     {'tool_name': 'Bash', 'tool_input': {'command': 'git status',
                                          'description': {'why': {'x': ['y']}}}}),
    ('protect-env-read', 'file_path',
     {'tool_name': 'Read', 'tool_input': {'file_path': 'README.md'}}),
])
def test_ordinary_calls_with_nested_input_stay_allowed(streams, template, field, payload):
    assert _guard(streams, template, field, payload) == 0
