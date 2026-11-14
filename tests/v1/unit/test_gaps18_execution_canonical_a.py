"""T-1583: the tool-call canonicalisation and workspace paths of archeus/core/execution/
canonical.py, lines 346-418 (canonicalise, _canonicalise, _text, workspace_path). Pure
functions: tmp_path for the workspace, a symlink probe that skips where the OS refuses
symlinks, and os.path.relpath raised for the other-drive probe. No subprocess, no network.
"""

import os

import pytest

from archeus.core.domain.actions import Action
from archeus.core.execution import canonical as C

def ctx_in(ws):
    return {'workdir': str(ws), 'branch': None}


def real(p):
    return os.path.realpath(str(p)).replace('\\', '/')


def test_structured_path_rules(tmp_path):
    ctx = ctx_in(tmp_path)
    unclassified = ([C._unclassified('Read')], True)
    assert C.canonicalise('Read', {'file_path': ''}, ctx) == unclassified
    assert C.canonicalise('Read', {'file_path': 5}, ctx) == unclassified
    assert C.canonicalise('Read', {}, ctx) == unclassified
    assert C.canonicalise('Edit', {'file_path': ''}, ctx) == ([C._unclassified('Edit')], True)
    assert C.canonicalise('Glob', {}, ctx) == (
        [Action(action_class='read', target='.', paths=('.',))], False)
    assert C.canonicalise('Glob', {'path': 'src'}, ctx) == (
        [Action(action_class='read', target='src', paths=('src',))], False)


def test_webfetch_host_or_unclassified(tmp_path):
    ctx = ctx_in(tmp_path)
    assert C.canonicalise('WebFetch', {'url': 5}, ctx) == ([C._unclassified('WebFetch')], True)
    assert C.canonicalise('WebFetch', {'url': 'https://'}, ctx) == (
        [C._unclassified('WebFetch')], True)
    url = 'https://Example.com:8443/a?b=1'
    assert C.canonicalise('WebFetch', {'url': url}, ctx) == (
        [Action(action_class='web', target=url, host='example.com', chip_host='example.com')],
        False)


def test_websearch_has_no_host(tmp_path):
    assert C.canonicalise('WebSearch', {'query': 'x'}, ctx_in(tmp_path)) == (
        [Action(action_class='web', target='search')], False)


def test_non_dict_input_is_a_command_and_empty_bash_is_unclassified(tmp_path):
    ctx = ctx_in(tmp_path)
    assert C.canonicalise('Bash', 'ls -la', ctx) == C.canonicalise(
        'Bash', {'command': 'ls -la'}, ctx)
    assert C.canonicalise('Bash', None, ctx) == ([C._unclassified('Bash')], True)
    assert C.canonicalise('Bash', {'command': ''}, ctx) == ([C._unclassified('Bash')], True)
    assert C.canonicalise('Bash', {'command': 5}, ctx) == ([C._unclassified('Bash')], True)


def test_nul_path_is_unclassified_not_a_crash(tmp_path):
    assert C.canonicalise('Read', {'file_path': 'a\x00b'}, ctx_in(tmp_path)) == (
        [C._unclassified('Read')], True)
    with pytest.raises(AttributeError):
        C.canonicalise('Read', {'file_path': 'x'}, None)


def test_workspace_path_without_workdir(monkeypatch):
    monkeypatch.setenv('HOME', '/fakehome')
    monkeypatch.setenv('USERPROFILE', '/fakehome')
    assert C.workspace_path('a/../b', None) == 'b'
    assert C.workspace_path('a/../b', '') == 'b'
    assert C.workspace_path('~/x/../y', '/some/ws') == '/fakehome/y'


def test_workspace_path_inside_and_outside(tmp_path):
    ws = tmp_path / 'ws'
    ws.mkdir()
    assert C.workspace_path('src/a.py', str(ws)) == 'src/a.py'
    assert C.workspace_path('.', str(ws)) == '.'
    assert C.workspace_path('../outside.txt', str(ws)) == real(ws / '..' / 'outside.txt')
    assert C.workspace_path(str(tmp_path / 'other.txt'), str(ws)) == real(
        tmp_path / 'other.txt')


def test_workspace_path_follows_symlink_out(tmp_path):
    ws, out = tmp_path / 'ws', tmp_path / 'out'
    ws.mkdir()
    out.mkdir()
    try:
        os.symlink(str(out), str(ws / 'link'), target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip('this platform refuses symlink creation')
    assert C.workspace_path('link/f.txt', str(ws)) == real(out / 'f.txt')


def test_workspace_path_other_drive(tmp_path, monkeypatch):
    ws = tmp_path / 'ws'
    ws.mkdir()
    expected = real(ws / 'src' / 'a')

    def other_drive(path, start=None):
        raise ValueError('path is on mount: another drive')
    monkeypatch.setattr(os.path, 'relpath', other_drive)
    assert C.workspace_path('src/a', str(ws)) == expected
