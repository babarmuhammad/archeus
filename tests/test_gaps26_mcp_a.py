"""T-1757 · round-29 gap probes for claude_sessions/mcp.py (branches no test pins).

Probes (file:line at the worktree tip):
 1. claude_sessions/mcp.py:108       XFAIL (strict): a FAILED server whose URL contains
                                     "auth" reads 'auth' (needs login), not 'fail'
                                     -> test_failed_server_with_auth_in_its_url_reads_fail
 2. claude_sessions/mcp.py:108       XFAIL (strict): a FAILED server whose URL contains "!"
                                     reads 'auth' rather than 'fail'
                                     -> test_failed_server_with_bang_in_its_url_reads_fail
 3. claude_sessions/mcp.py:105       the 'claude.ai ' prefix is stripped from the name
                                     -> test_claude_ai_prefix_is_stripped_from_the_name
 4. claude_sessions/mcp.py:412-415   the status line lists only the connected servers,
                                     in order, and never auth or fail ones
                                     -> test_status_line_names_only_connected_servers
 5. claude_sessions/mcp.py:266-275   mcp_cli against a Codex home runs the Codex binary
                                     with the verb, timeout and that account's env
                                     -> test_mcp_cli_on_a_codex_home_runs_the_codex_binary
 6. claude_sessions/mcp.py:180       a cfgdir routes the global CLAUDE.md write to that
                                     home; the default file is untouched
                                     -> test_md_write_for_one_home_never_touches_the_default
 7. claude_sessions/mcp.py:203-204   appending a block to a CRLF file keeps the existing
                                     bytes outside the new section
                                     -> test_crlf_file_keeps_its_bytes_when_a_block_is_appended
 8. claude_sessions/mcp.py:394-395   XFAIL (strict): a removal cancelled mid-run is still
                                     flashed as "Removed"; the cancelled flag is ignored
                                     -> test_cancelled_removal_is_not_flashed_as_removed
 9. claude_sessions/mcp.py:321       XFAIL (strict): "Re-check status" reads through the
                                     30s cache (no refresh=True), so a server change
                                     stays invisible until the TTL runs out
                                     -> test_recheck_status_bypasses_the_cache

Everything is a fake: proc.run, run_with_progress, menu, pager, confirm, flash, the
harness lookup and the executable lookup. Files live under tmp_path. No real
subprocess, no network, no account home. Nothing here starts an MCP server.
"""
import os
import re
from types import SimpleNamespace

import pytest

from claude_sessions import config as _c
from claude_sessions import proc as _proc

_real_get_claude_exe = _c.get_claude_exe
_c.get_claude_exe = lambda: None                # noqa: E731 — import guard only
try:
    from claude_sessions import mcp as mcp_mod
finally:
    _c.get_claude_exe = _real_get_claude_exe

FAKE_EXE = os.path.join('C:', os.sep, 'fake', 'claude.exe')
FAKE_CODEX = os.path.join('C:', os.sep, 'fake', 'codex.exe')
_ANSI = re.compile(r'\x1b\[[0-9;]*m')


@pytest.fixture(autouse=True)
def _isolated_module_state(monkeypatch):
    monkeypatch.setattr(mcp_mod, '_status_cache', {})
    monkeypatch.setattr(mcp_mod, 'mcp_servers', [])
    monkeypatch.setattr(mcp_mod, '_mcp_ready', True)
    monkeypatch.setattr(mcp_mod, '_mcp_error', False)


def _list_output(stdout):
    """proc.run stand-in whose `claude mcp list` text is `state['out']`."""
    state = {'out': stdout, 'calls': []}

    def run(argv, **kw):
        state['calls'].append((argv, kw))
        return SimpleNamespace(stdout=state['out'], stderr='', returncode=0)

    return state, run


def _status_of(monkeypatch, line):
    state, run = _list_output(f'Checking MCP server health...\n\n{line}\n')
    monkeypatch.setattr(mcp_mod, 'get_claude_exe', lambda: FAKE_EXE)
    monkeypatch.setattr(_proc, 'run', run)
    return dict(mcp_mod.get_mcp_status(refresh=True))


# ── 1-2. a failed server must not read as 'needs auth' ───────────────────────

@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/mcp.py:108 tests 'auth' in the WHOLE line, URL included, so a "
    "failed server whose URL names auth reads 'auth' (login needed) instead of 'fail'"))
def test_failed_server_with_auth_in_its_url_reads_fail(monkeypatch):
    line = 'oauth-proxy: https://auth.example.com/mcp (HTTP) - ✘ Failed to connect'
    assert _status_of(monkeypatch, line) == {'oauth-proxy': 'fail'}


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/mcp.py:108 tests '!' in the WHOLE line, so a bang in a failed "
    "server's URL reads 'auth' instead of 'fail'"))
def test_failed_server_with_bang_in_its_url_reads_fail(monkeypatch):
    line = 'hook-host: https://x.example.com/mcp?t=! (HTTP) - ✘ Failed to connect'
    assert _status_of(monkeypatch, line) == {'hook-host': 'fail'}


# ── 3. name prefix ───────────────────────────────────────────────────────────

def test_claude_ai_prefix_is_stripped_from_the_name(monkeypatch):
    line = 'claude.ai Gmail: https://gmail.mcp.example.com/mcp (HTTP) - ✔ Connected'
    assert _status_of(monkeypatch, line) == {'Gmail': 'ok'}


# ── 4. status line ───────────────────────────────────────────────────────────

def test_status_line_names_only_connected_servers(monkeypatch):
    monkeypatch.setattr(mcp_mod, 'mcp_servers',
                        [('a', 'ok'), ('b', 'auth'), ('c', 'fail'), ('d', 'ok')])
    tokens = _ANSI.sub('', mcp_mod.mcp_status_line()).split()
    assert tokens == ['MCP:', '✔', 'a', '✔', 'd']


# ── 5. Codex home through mcp_cli ────────────────────────────────────────────

def test_mcp_cli_on_a_codex_home_runs_the_codex_binary(monkeypatch, tmp_path):
    import claude_sessions.harnesses as _h
    home = str(tmp_path / 'codex-home')
    calls = []

    def run(argv, **kw):
        calls.append((argv, kw))
        return SimpleNamespace(stdout='srv  enabled', stderr='', returncode=0)

    monkeypatch.setattr(_h, 'of', lambda cfgdir=None: {
        'id': 'codex', 'label': 'Codex', 'exe_names': ['codex.exe']})
    monkeypatch.setattr(_h, 'exe', lambda hid=None: FAKE_CODEX)
    monkeypatch.setattr(_c, 'account_env', lambda cfgdir=None, harness=None: {'K': 'v'})
    monkeypatch.setattr(_proc, 'run', run)
    ok, out = mcp_mod.mcp_cli(['list', '--json'], cfgdir=home, timeout=7)
    assert (ok, out) == (True, 'srv  enabled')
    assert calls == [([FAKE_CODEX, 'mcp', 'list', '--json'],
                      {'env': {'K': 'v'}, 'timeout': 7})]


# ── 6. the cfgdir decides which CLAUDE.md is written ─────────────────────────

def test_md_write_for_one_home_never_touches_the_default(monkeypatch, tmp_path):
    home = tmp_path / 'acct'
    default = tmp_path / 'default' / 'CLAUDE.md'
    home.mkdir()
    default.parent.mkdir()
    monkeypatch.setattr(_c, 'global_claude_md', str(default))

    assert mcp_mod.update_global_claude_md_mcp('srv', 'doc', cfgdir=str(home)) is True

    written = (home / 'CLAUDE.md').read_text(encoding='utf-8')
    assert '<!-- MCP:srv:START -->' in written
    assert not default.exists()


# ── 7. CRLF append ───────────────────────────────────────────────────────────

def test_crlf_file_keeps_its_bytes_when_a_block_is_appended(monkeypatch, tmp_path):
    path = str(tmp_path / 'CLAUDE.md')
    original = b'# Mine\r\nNotes that must survive\r\n'
    with open(path, 'wb') as f:
        f.write(original)
    monkeypatch.setattr(_c, 'global_claude_md_for', lambda cfgdir=None: path)

    assert mcp_mod.update_global_claude_md_mcp('srv', 'doc') is True

    with open(path, 'rb') as f:
        data = f.read()
    assert data.startswith(original)
    assert b'<!-- MCP:srv:START -->' in data


# ── 8. cancelled removal ─────────────────────────────────────────────────────

@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/mcp.py:394-395 discards _mcp_run's result and cancelled flag, "
    "so a removal the user cancelled mid-run is flashed as 'Removed srv'"))
def test_cancelled_removal_is_not_flashed_as_removed(monkeypatch):
    flashes = []
    runs = []

    def prog(argv, crumbs, label, **kw):
        runs.append(argv[2:])
        return ('server info', False) if argv[2] == 'get' else (None, True)

    pages = iter(['d', None])
    monkeypatch.setattr(mcp_mod, 'get_claude_exe', lambda: FAKE_EXE)
    monkeypatch.setattr(mcp_mod, 'run_with_progress', prog)
    monkeypatch.setattr(mcp_mod, 'pager', lambda *a, **k: next(pages))
    monkeypatch.setattr(mcp_mod, 'menu', lambda items, title: 'user')
    monkeypatch.setattr(mcp_mod, 'confirm', lambda *a, **k: True)
    monkeypatch.setattr(mcp_mod, 'flash', lambda msg, **k: flashes.append(msg))

    mcp_mod._mcp_detail('srv')

    assert runs == [['get', 'srv'], ['remove', 'srv', '-s', 'user']]
    assert not any(m.startswith('Removed') for m in flashes)


# ── 9. Re-check status goes through the cache ────────────────────────────────

@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/mcp.py:321 calls get_mcp_status() without refresh=True, so "
    "'Re-check status' returns the 30s cached list; the comment at mcp.py:21-22 says "
    "every MCP page action busts the cache"))
def test_recheck_status_bypasses_the_cache(monkeypatch):
    state, run = _list_output('a: https://a.example.com/mcp (HTTP) - ✔ Connected\n')
    answers = iter(['__refresh__', None])

    def menu_stub(items, title):
        if state['out'].count('\nb:') == 0 and len(state['calls']) >= 1:
            state['out'] += 'b: https://b.example.com/mcp (HTTP) - ✔ Connected\n'
        return next(answers)

    monkeypatch.setattr(mcp_mod, 'get_claude_exe', lambda: FAKE_EXE)
    monkeypatch.setattr(_proc, 'run', run)
    monkeypatch.setattr(mcp_mod, 'menu', menu_stub)
    monkeypatch.setattr(mcp_mod, 'flash', lambda *a, **k: None)

    mcp_mod.mcp_manager_menu()

    assert [name for name, _ in mcp_mod.mcp_servers] == ['a', 'b']
