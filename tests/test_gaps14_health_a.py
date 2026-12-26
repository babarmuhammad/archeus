"""T-1470: claude_sessions/health.py project-check helpers (101-181: _check_claudemd,
_check_memory, _check_dirs, _check_burn). ONE new test file; no source file edited.

Dependencies are monkeypatched on their own modules (memory.load_memory,
workspace.load_manifest, repos._git, sessions.load_add_dirs and load_extra_paths,
usage._data and _extract_windows, mcp flags, health.tokens_estimate). CLAUDE.md
lives under tmp_path. No git, no network, no real home.

Candidate branches, highest risk first:
  1  135-146   staleness needs a manifest base AND a non-empty HEAD; _git None is silent
  2  142       HEAD compare: _git output is stripped at line 140 before the compare
  3  130-134   pending_units 0 and missing are silent
  4  124-128   no entities returns one info row and skips the other checks
  5  105-112   invalid UTF-8 CLAUDE.md warns once, token estimate not reached
  6  112-115   token warning is strictly greater than CLAUDEMD_TOKEN_WARN
  7  116-117   unreadable CLAUDE.md is swallowed
  8  153-159   add-dir and extra-PATH lists both report (probe that a loader raises: DROPPED)
  9  173-176   burn advice only for label 'session' at >= BURN_WARN_PCT
  10 167-172   burn lock is free after an _extract_windows error (lock is not held during it)
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from claude_sessions import health
from claude_sessions import mcp as mcp_mod
from claude_sessions import memory as memory_mod
from claude_sessions import repos
from claude_sessions import sessions
from claude_sessions import usage as usage_mod
from claude_sessions import workspace

STALE_MSG = 'memory may be stale (repo HEAD moved since build)'


@pytest.fixture
def mem(monkeypatch):
    state = {'entities': ['e'], 'pending_units': 0, 'manifest': {}, 'git': 'def\n', 'calls': []}

    def load_memory(*_a, **_k):
        return {'entities': state['entities'], 'pending_units': state['pending_units']}

    def load_manifest(*_a, **_k):
        return state['manifest']

    def git(args, *_a, **_k):
        state['calls'].append(args)
        return state['git']

    monkeypatch.setattr(memory_mod, 'load_memory', load_memory)
    monkeypatch.setattr(workspace, 'load_manifest', load_manifest)
    monkeypatch.setattr(repos, '_git', git)
    return state


def _stale_manifest(head='abc'):
    return {'operations': {'memory': {'head_at_gen': head}}}


def test_memory_stale_needs_both_heads(mem, tmp_path):
    mem['manifest'] = _stale_manifest()
    mem['git'] = 'def\n'
    issues = health._check_memory(str(tmp_path), None)
    assert [(s, m) for s, m, _h in issues] == [('info', STALE_MSG)]

    mem['git'] = None
    assert health._check_memory(str(tmp_path), None) == []
    mem['git'] = ''
    assert health._check_memory(str(tmp_path), None) == []

    mem['git'] = 'def\n'
    mem['manifest'] = {'operations': {'memory': {}}}
    assert health._check_memory(str(tmp_path), None) == []


def test_memory_stale_compares_stripped_head(mem, tmp_path):
    mem['manifest'] = _stale_manifest('abc')
    mem['git'] = 'abc\n'
    assert health._check_memory(str(tmp_path), None) == []
    mem['git'] = 'def\n'
    assert [m for _s, m, _h in health._check_memory(str(tmp_path), None)] == [STALE_MSG]


def test_pending_units_zero_silent(mem, tmp_path):
    mem['pending_units'] = 0
    assert health._check_memory(str(tmp_path), None) == []
    mem['pending_units'] = None
    assert health._check_memory(str(tmp_path), None) == []


def test_pending_units_reported_when_truthy(mem, tmp_path):
    mem['pending_units'] = 3
    out = health._check_memory(str(tmp_path), None)
    assert [(s, m) for s, m, _h in out] == [('info', '3 module(s) still queued for memory')]


def test_no_entities_short_circuits(mem, tmp_path):
    mem['entities'] = []
    mem['pending_units'] = 5
    mem['manifest'] = _stale_manifest()
    mem['git'] = 'def\n'
    out = health._check_memory(str(tmp_path), None)
    assert [(s, m) for s, m, _h in out] == [('info', 'no semantic memory yet')]
    assert mem['calls'] == []


def test_claudemd_invalid_utf8_warns_only(monkeypatch, tmp_path):
    (tmp_path / 'CLAUDE.md').write_bytes(b'\xff\xfe bad \x80 bytes')

    def boom(_text):
        raise AssertionError('token estimate must not run on undecodable text')

    monkeypatch.setattr(health, 'tokens_estimate', boom)
    out = health._check_claudemd(str(tmp_path))
    assert [(s, m) for s, m, _h in out] == [('warn', 'CLAUDE.md is not valid UTF-8')]


@pytest.mark.parametrize('tokens, expect', [(1500, False), (1501, True)])
def test_claudemd_token_boundary_strict(monkeypatch, tmp_path, tokens, expect):
    (tmp_path / 'CLAUDE.md').write_text('x\n', encoding='utf-8')
    monkeypatch.setattr(health, 'tokens_estimate', lambda _t: tokens)
    out = health._check_claudemd(str(tmp_path))
    if expect:
        assert [(s, m) for s, m, _h in out] == [
            ('warn', 'CLAUDE.md is heavy (~%d tok, loads EVERY session)' % tokens)]
    else:
        assert out == []


def test_claudemd_read_error_silent(monkeypatch, tmp_path):
    (tmp_path / 'CLAUDE.md').write_text('x\n', encoding='utf-8')

    def unreadable(*_a, **_k):
        raise OSError('denied')

    monkeypatch.setattr(health, 'open', unreadable, raising=False)
    assert health._check_claudemd(str(tmp_path)) == []


def test_check_dirs_both_lists_reported(monkeypatch, tmp_path):
    present = str(tmp_path)
    missing_add = os.path.join(str(tmp_path), 'no-add')
    missing_path = os.path.join(str(tmp_path), 'no-path')
    monkeypatch.setattr(sessions, 'load_add_dirs', lambda _f: [missing_add, present])
    monkeypatch.setattr(sessions, 'load_extra_paths', lambda _f: [missing_path])
    out = health._check_dirs(str(tmp_path))
    assert [(s, m) for s, m, _h in out] == [
        ('warn', '--add-dir path missing: ' + missing_add),
        ('warn', 'extra PATH missing: ' + missing_path),
    ]


def test_check_dirs_none_is_silent(monkeypatch, tmp_path):
    monkeypatch.setattr(sessions, 'load_add_dirs', lambda _f: None)
    monkeypatch.setattr(sessions, 'load_extra_paths', lambda _f: None)
    assert health._check_dirs(str(tmp_path)) == []


@pytest.fixture
def burn(monkeypatch):
    monkeypatch.setattr(usage_mod, '_data', {'raw': 1})
    return monkeypatch


def test_burn_session_only_at_threshold(burn):
    burn.setattr(usage_mod, '_extract_windows', lambda _d: [('weekly', 99, None)])
    assert health._check_burn() == []
    burn.setattr(usage_mod, '_extract_windows', lambda _d: [('session', 69, None)])
    assert health._check_burn() == []
    burn.setattr(usage_mod, '_extract_windows', lambda _d: [('session', 70, None)])
    out = health._check_burn()
    assert [(s, m) for s, m, _h in out] == [('warn', 'session window at 70%')]


def test_burn_releases_lock_on_error(burn):
    def broken(_d):
        raise RuntimeError('window parse failed')

    burn.setattr(usage_mod, '_extract_windows', broken)
    assert health._check_burn() == []
    assert usage_mod._lock.acquire(blocking=False)
    usage_mod._lock.release()


def test_mcp_failure_warns_only_when_ready_and_errored(monkeypatch):
    monkeypatch.setattr(mcp_mod, '_mcp_ready', True)
    monkeypatch.setattr(mcp_mod, '_mcp_error', 'boom')
    assert [(s, m) for s, m, _h in health._check_mcp()] == [('warn', 'MCP check failed: boom')]
    monkeypatch.setattr(mcp_mod, '_mcp_ready', False)
    assert health._check_mcp() == []
    monkeypatch.setattr(mcp_mod, '_mcp_ready', True)
    monkeypatch.setattr(mcp_mod, '_mcp_error', '')
    assert health._check_mcp() == []
