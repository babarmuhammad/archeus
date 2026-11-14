"""T-1572 · test gaps in claude_sessions/logbash_hook.py: the Bash log write,
rotation, the denial branch and the input guards (36-114 at tip d4999921).

Seams: store.workdir -> tmp_path, archeus.core.redact.redact (identity unless a
test replaces it), claude_sessions.automode.record -> a list, the module's
_MAX_BYTES / _KEEP_BYTES, sys.stdin -> io.StringIO. In-process, no subprocess.
"""

import io
import json
import os
import sys

import pytest

from claude_sessions import automode
from claude_sessions import logbash_hook as lb
from claude_sessions import store


@pytest.fixture(autouse=True)
def _seams(monkeypatch, tmp_path):
    monkeypatch.setattr(store, 'workdir', lambda cwd: str(tmp_path))
    monkeypatch.setattr(automode, 'record', lambda *a: None)
    import archeus.core.redact as redact_mod
    monkeypatch.setattr(redact_mod, 'redact', lambda s: s)
    return tmp_path


@pytest.fixture
def denials(monkeypatch):
    calls = []
    monkeypatch.setattr(automode, 'record', lambda *a: calls.append(a))
    return calls


def _feed(monkeypatch, payload):
    text = payload if isinstance(payload, str) else json.dumps(payload)
    monkeypatch.setattr(sys, 'stdin', io.StringIO(text))


def _log(tmp_path):
    return os.path.join(str(tmp_path), 'bash-log.txt')


@pytest.mark.parametrize('ti', ['git status', ['git status'], 7, None])
def test_command_of_non_dict_tool_input(ti):
    assert lb._command_of({'tool_input': ti}) == ''


def test_command_of_key_order_and_blank_skip():
    assert lb._command_of({'tool_input': {'command': '   ', 'file_path': '  a.py  ',
                                          'path': 'x'}}) == 'a.py'
    assert lb._command_of({'tool_input': {'pattern': 'p', 'url': 'u', 'path': 'x'}}) == 'x'
    assert lb._command_of({'tool_input': {'url': 'https://h/p', 'pattern': 'p'}}) == 'https://h/p'
    assert lb._command_of({'tool_input': {'command': ' git  log ', 'file_path': 'a'}}) == 'git  log'
    assert lb._command_of({'tool_input': {'command': 5, 'file_path': 'a'}}) == 'a'


@pytest.mark.parametrize('raw', ['not json{', '', '["git status"]', '"git status"'])
def test_main_bad_or_non_dict_payload(monkeypatch, tmp_path, denials, raw):
    _feed(monkeypatch, raw)
    assert lb.main([]) == 0
    _feed(monkeypatch, raw)
    assert lb.main(['--denied']) == 0
    assert not os.path.exists(_log(tmp_path))
    assert denials == []


def test_main_cwd_fallback(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(store, 'workdir', lambda cwd: seen.append(cwd) or str(tmp_path))
    monkeypatch.chdir(tmp_path)
    _feed(monkeypatch, {'tool_input': {'command': 'ls'}})
    assert lb.main([]) == 0
    assert seen == [os.getcwd()]


@pytest.mark.parametrize('extra, reason', [
    ({'permission_decision_reason': 'deny rule', 'reason': 'other'}, 'deny rule'),
    ({'reason': 'other'}, 'other'),
    ({}, ''),
])
def test_main_denied_branch_reason_precedence(monkeypatch, tmp_path, denials, extra, reason):
    payload = {'cwd': str(tmp_path), 'tool_name': 'Read',
               'tool_input': {'file_path': '.env'}}
    payload.update(extra)
    _feed(monkeypatch, payload)
    assert lb.main(['--denied']) == 0
    assert denials == [(str(tmp_path), 'Read', '.env', reason)]
    assert not os.path.exists(_log(tmp_path)), 'a denial must not reach the bash log'


@pytest.mark.parametrize('ti', [{'command': ''}, {'command': '   '}, {}, None])
def test_main_empty_command_writes_nothing(monkeypatch, tmp_path, ti):
    _feed(monkeypatch, {'tool_input': ti})
    assert lb.main([]) == 0
    assert not os.path.exists(_log(tmp_path))


def test_main_appends_redacted_command(monkeypatch, tmp_path):
    import archeus.core.redact as redact_mod
    monkeypatch.setattr(redact_mod, 'redact', lambda s: 'R<' + s + '>')
    _feed(monkeypatch, {'tool_input': {'command': '  pytest -q  '}})
    assert lb.main([]) == 0
    _feed(monkeypatch, {'tool_input': {'command': 'echo café'}})
    assert lb.main([]) == 0
    with open(_log(tmp_path), encoding='utf-8') as f:
        assert f.read() == 'R<pytest -q>\nR<echo café>\n'


def test_main_redact_import_failure_skips(monkeypatch, tmp_path):
    monkeypatch.setitem(sys.modules, 'archeus.core.redact', None)
    _feed(monkeypatch, {'tool_input': {'command': 'ls'}})
    assert lb.main([]) == 0
    assert not os.path.exists(_log(tmp_path))


def test_rotate_below_cap_untouched(monkeypatch, tmp_path):
    monkeypatch.setattr(lb, '_MAX_BYTES', 10)
    monkeypatch.setattr(lb, '_KEEP_BYTES', 4)
    p = tmp_path / 'log.txt'
    p.write_bytes(b'0123456789')
    lb._rotate(str(p))
    assert p.read_bytes() == b'0123456789'


def test_rotate_keeps_tail_whole_lines(monkeypatch, tmp_path):
    monkeypatch.setattr(lb, '_MAX_BYTES', 10)
    monkeypatch.setattr(lb, '_KEEP_BYTES', 7)
    p = tmp_path / 'log.txt'
    p.write_bytes(b'L1\nL2\nL3\nL4\nL5\n')
    lb._rotate(str(p))
    assert p.read_bytes() == b'L4\nL5\n'

    monkeypatch.setattr(lb, '_KEEP_BYTES', 6)
    p.write_bytes(b'aa\nbbbbbbbb\ncc\n')
    lb._rotate(str(p))
    assert p.read_bytes() == b'cc\n', 'the partial first line is dropped'


def test_rotate_single_long_line_kept(monkeypatch, tmp_path):
    monkeypatch.setattr(lb, '_MAX_BYTES', 10)
    monkeypatch.setattr(lb, '_KEEP_BYTES', 5)
    p = tmp_path / 'log.txt'
    p.write_bytes(b'x' * 30)
    lb._rotate(str(p))
    assert p.read_bytes() == b'x' * 5


def test_main_string_tool_input_raises_probe(monkeypatch):
    _feed(monkeypatch, {'tool_input': 'git status'})
    with pytest.raises(AttributeError):
        lb.main([])
