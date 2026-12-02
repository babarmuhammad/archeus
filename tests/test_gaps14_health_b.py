"""T-1471: claude_sessions/health.py session log, bash history and allowlist write
(182-285: _check_mcp, append_session_log, frequent_bash_commands, propose_allowlist).
All paths under tmp_path (harness.Sandbox
repoints the config root). diffview.confirm and config.write_atomic are faked.

Candidate branches, highest risk first:
  1  266-275   a non-object or unreadable project settings.json is refused with an
               error and never rewritten (used to raise, or to be replaced by {})
  2  262-263, 265-270   no candidates returns before any read; missing settings starts at {}
  3  272-274   all candidates already allowed: no diff shown
  4  275-279   rejected diff returns (0, 'rejected') and writes nothing
  5  280-282   failed write returns (0, 'could not write <path>')
  6  247-253   non-dict tool input: DROPPED (real Claude Code transcripts always carry an object)
  7  253       a redacted first word is skipped; a mixed-case word is lowered before the test
  8  255       min_count 3 and top_k 10; ties keep Counter insertion order
  9  221-226   a session log over 400 lines keeps its last 400 lines
  10 222       hand-edited log without trailing newline: DROPPED (not reachable from the writer;
               asserting the glued line would pin a defect)
  + 205-209, 230-232   absent transcript and any exception return False with no write
  + 130-146 of _check_mcp: a ready-and-errored MCP check warns

Strict xfail, probe 1, checked against the source end to end:
  health.py:268 json.load of the project settings.json; health.py:271
  `(cur.get('permissions') or {})` runs on whatever JSON value came back. Only a dict
  has .get, so `[]`, `null`, `"x"` and a non-dict `permissions` raise AttributeError,
  which the try at 267-270 does not cover (it wraps only the load). The fake intercepts
  the calls the code makes: write_atomic and diffview.confirm are never reached.
  No existing test pins it: tests/test_health.py:62 and tests/test_gaps3_claude_sessions_ccsettings.py
  use valid object settings only. denygen.merge_deny (denygen.py:85-86) refuses a
  non-dict and returns None, which is the convention the card names.
  Real callers with no try at the call site: gui_api.py:1914 (api_health_allowlist) and
  workspace.py:860 (the P key in the workspace screen).
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from harness import Sandbox

from claude_sessions import config as cfg
from claude_sessions import diffview
from claude_sessions import health
from claude_sessions import mcp as mcp_mod
from claude_sessions import sessions
from claude_sessions import store


def _history(folder, commands, name='aaa.jsonl'):
    lines = [{'message': {'role': 'assistant', 'content': [
        {'type': 'tool_use', 'name': 'Bash', 'input': {'command': c}}]}} for c in commands]
    with open(os.path.join(folder, name), 'w', encoding='utf-8') as f:
        for o in lines:
            f.write(json.dumps(o) + '\n')


def _settings_path(actual):
    return os.path.join(actual, '.claude', 'settings.json')


def _write_settings(actual, text):
    os.makedirs(os.path.join(actual, '.claude'), exist_ok=True)
    with open(_settings_path(actual), 'w', encoding='utf-8') as f:
        f.write(text)


@pytest.fixture
def world(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    actual, _enc, folder, _sids = sb.add_project('alpha', n_sessions=0)
    calls = {'confirm': [], 'write': []}
    state = {'confirm': True, 'write': True}

    def confirm(old, new, title):
        calls['confirm'].append((old, new, title))
        return state['confirm']

    def write_atomic(path, text, mode=None):
        calls['write'].append((path, text))
        return state['write']

    monkeypatch.setattr(diffview, 'confirm', confirm)
    monkeypatch.setattr(cfg, 'write_atomic', write_atomic)
    return {'actual': actual, 'folder': folder, 'calls': calls, 'state': state,
            'monkeypatch': monkeypatch}


def test_allowlist_no_history_no_write(world):
    res = health.propose_allowlist(world['actual'], world['folder'])
    assert res == (0, 'no repeated Bash commands found in history')
    assert world['calls']['confirm'] == [] and world['calls']['write'] == []


def test_allowlist_all_present_no_diff(world):
    _history(world['folder'], ['git log'] * 3)
    _write_settings(world['actual'], json.dumps({'permissions': {'allow': ['Bash(git:*)']}}))
    res = health.propose_allowlist(world['actual'], world['folder'])
    assert res == (0, 'all frequent commands already allowed')
    assert world['calls']['confirm'] == [] and world['calls']['write'] == []


def test_allowlist_rejected_writes_nothing(world):
    _history(world['folder'], ['git log'] * 3)
    world['state']['confirm'] = False
    res = health.propose_allowlist(world['actual'], world['folder'])
    assert res == (0, 'rejected')
    assert len(world['calls']['confirm']) == 1
    assert world['calls']['write'] == []
    assert not os.path.exists(_settings_path(world['actual']))


def test_allowlist_write_failure_message(world):
    _history(world['folder'], ['git log'] * 3)
    world['state']['write'] = False
    res = health.propose_allowlist(world['actual'], world['folder'])
    sp = os.path.join(world['actual'], '.claude', 'settings.json')
    assert res == (0, 'could not write %s' % sp)
    assert [p for p, _t in world['calls']['write']] == [sp]


def test_allowlist_writes_new_rules_on_approve(world):
    _history(world['folder'], ['git log'] * 3)
    _write_settings(world['actual'], json.dumps({'model': 'x', 'permissions': {'deny': ['Read(./.env)']}}))
    res = health.propose_allowlist(world['actual'], world['folder'])
    assert res == (1, '')
    (_p, text), = world['calls']['write']
    written = json.loads(text)
    assert written['model'] == 'x'
    assert written['permissions'] == {'deny': ['Read(./.env)'], 'allow': ['Bash(git:*)']}


@pytest.mark.parametrize('settings_text', ['[]', 'null', '{"permissions": "x"}', '{"model": "x",'])
def test_allowlist_refuses_non_object_settings(world, settings_text):
    _history(world['folder'], ['git log'] * 3)
    _write_settings(world['actual'], settings_text)
    n, err = health.propose_allowlist(world['actual'], world['folder'])
    assert n == 0 and err
    assert world['calls']['write'] == []
    assert world['calls']['confirm'] == []


def test_bash_redacted_first_word_skipped(world):
    _history(world['folder'], ['sk-ant-api03-AAAAAAAAAAAAAAAAAAAAAA status'] * 3
             + ['Git status', 'GIT log', 'git diff'])
    assert health.frequent_bash_commands(world['folder']) == [('git', 3)]


def test_bash_history_threshold_and_top_k(world):
    cmds = []
    for i in range(12):
        cmds += ['cmd%d run' % i] * 3
    cmds += ['npm test'] * 2
    _history(world['folder'], cmds)
    got = health.frequent_bash_commands(world['folder'])
    assert got == [('cmd%d' % i, 3) for i in range(10)]
    assert all(w != 'npm' for w, _c in got)


def test_session_log_keeps_last_400(world, monkeypatch, tmp_path):
    actual, folder = world['actual'], world['folder']
    transcript = tmp_path / 'sess.jsonl'
    transcript.write_text('', encoding='utf-8')
    monkeypatch.setattr(store, 'transcript_path', lambda _f, _s: str(transcript))
    monkeypatch.setattr(sessions, 'get_session_info', lambda _p: ('goal text', 1))
    monkeypatch.setattr(sessions, 'session_changed_files', lambda _p: [])

    def real_write(path, text, mode=None):   # the world fixture's fake writes nothing
        with open(path, 'w', encoding='utf-8') as f:
            f.write(text)
        return True

    monkeypatch.setattr(cfg, 'write_atomic', real_write)
    log = os.path.join(actual, health.SESSION_LOG)
    os.makedirs(os.path.dirname(log), exist_ok=True)
    with open(log, 'w', encoding='utf-8') as f:
        f.write(''.join('old %d\n' % i for i in range(500)))
    assert health.append_session_log(actual, folder, 'abcdef1234567890') is True
    lines = open(log, encoding='utf-8').read().splitlines()
    assert len(lines) == 400
    assert lines[0] == 'old 103'
    assert lines[-2] == 'goal: goal text'
    assert lines[-3].startswith('## ') and 'abcdef12' in lines[-3]


def test_session_log_absent_transcript_false(world, monkeypatch, tmp_path):
    actual, folder = world['actual'], world['folder']
    monkeypatch.setattr(store, 'transcript_path', lambda _f, _s: str(tmp_path / 'none.jsonl'))
    assert health.append_session_log(actual, folder, 'abcdef1234567890') is False
    assert not os.path.exists(os.path.join(actual, health.SESSION_LOG))


def test_session_log_error_returns_false(world, monkeypatch, tmp_path):
    actual, folder = world['actual'], world['folder']
    transcript = tmp_path / 'sess.jsonl'
    transcript.write_text('', encoding='utf-8')
    monkeypatch.setattr(store, 'transcript_path', lambda _f, _s: str(transcript))

    def broken(_p):
        raise RuntimeError('transcript unreadable')

    monkeypatch.setattr(sessions, 'session_changed_files', broken)
    assert health.append_session_log(actual, folder, 'abcdef1234567890') is False
    assert not os.path.exists(os.path.join(actual, health.SESSION_LOG))


def test_mcp_warns_only_when_ready_and_errored(monkeypatch):
    monkeypatch.setattr(mcp_mod, '_mcp_ready', True)
    monkeypatch.setattr(mcp_mod, '_mcp_error', 'handshake failed')
    assert [(s, m) for s, m, _h in health._check_mcp()] == [
        ('warn', 'MCP check failed: handshake failed')]
    monkeypatch.setattr(mcp_mod, '_mcp_ready', False)
    assert health._check_mcp() == []
