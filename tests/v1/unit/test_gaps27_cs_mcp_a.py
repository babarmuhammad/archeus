"""T-1845 · round-27 probes for claude_sessions/mcp.py, the branches the existing
MCP suites do not pin (test_gaps3/7/11/14/26, test_tui_mcp.py, harness.py).

Scope note: mcp.py never reads an MCP config file. Server rows come from the
`claude mcp list` text (get_mcp_status, mcp.py:28-120) and the Codex `--json`
rows; the config readers live in archeus/harnesses/sources.py and skillscan.py,
outside this card. The config-shape probes are therefore written against the
text the CLI prints, and the two project-path probes against the cfgdir that
get_mcp_status and account_env resolve.

Probes (file:line at the worktree tip):
 1. mcp.py:97-100        CRLF output splits into clean rows (pass)
 2. mcp.py:105           XFAIL (strict): a UTF-8 BOM on a server line stays in the name
 3. mcp.py:103-104       a line with no ':' is dropped, never listed (pass)
 4. mcp.py:103-105       XFAIL (strict): a line that starts with ':' yields an empty-name row
 5. mcp.py:97-112        duplicate names are both kept in CLI order; no scope precedence
                         exists here, the CLI owns it (pass, pins the pass-through)
 6. mcp.py:105-106       URL userinfo and a token in failure text never reach the rows
                         or the status line (pass)
 7. mcp.py:386-392       the detail pager shows `claude mcp get` output verbatim,
                         env values included (pass; open question for the owner)
 8. mcp.py:105           XFAIL (strict): an ESC sequence in a server name reaches the row
 9. mcp.py:173-205       XFAIL (strict): a model reply that contains its own END marker
                         writes a block that every later update refuses
10. mcp.py:65-70 /      a `~` and a `$VAR` cfgdir resolve to the same status-cache entry
    config.py:958-970    (pass)
11. config.py:934-955   the spawn env carries the expanded account home, not the raw
    mcp.py:65-70         string the caller passed (pass)
12. mcp.py:226-230      the global-CLAUDE.md menu on an unreadable file opens the editor
                         and writes nothing (pass)
13. mcp.py:173-197 /    an unreadable CLAUDE.md on the analyse-then-write path is never
    mcp.py:226-245       written and the menu reports the failure (pass)

Every config root is under tmp_path, with HOME and USERPROFILE pointed there. The
CLI, the runner, the pager, the menu, the editor, the model call and the atomic
writer are faked. No subprocess, socket or account home is touched.
"""
import builtins
import os
from types import SimpleNamespace

import pytest

from claude_sessions import config as _c
from claude_sessions import memory
from claude_sessions import proc as _proc

_real_get_claude_exe = _c.get_claude_exe
_c.get_claude_exe = lambda: None                # noqa: E731 — import guard only
try:
    from claude_sessions import mcp as mcp_mod
finally:
    _c.get_claude_exe = _real_get_claude_exe

FAKE_EXE = os.path.join('C:', os.sep, 'fake', 'claude.exe')
HEADER = 'Checking MCP server health...\n\n'


@pytest.fixture(autouse=True)
def _isolated(monkeypatch, tmp_path):
    home = tmp_path / 'home'
    home.mkdir()
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('USERPROFILE', str(home))
    monkeypatch.setattr(mcp_mod, '_status_cache', {})
    monkeypatch.setattr(mcp_mod, 'mcp_servers', [])
    monkeypatch.setattr(mcp_mod, '_mcp_ready', True)
    monkeypatch.setattr(mcp_mod, '_mcp_error', False)
    monkeypatch.setattr(mcp_mod, 'get_claude_exe', lambda: FAKE_EXE)


def _fake_cli(monkeypatch, stdout, stderr=''):
    """Replace proc.run; returns the list of argv/kw calls it received."""
    calls = []

    def run(argv, **kw):
        calls.append((argv, kw))
        return SimpleNamespace(stdout=stdout, stderr=stderr, returncode=0)

    monkeypatch.setattr(_proc, 'run', run)
    return calls


def _rows(monkeypatch, stdout, stderr=''):
    _fake_cli(monkeypatch, stdout, stderr)
    return mcp_mod.get_mcp_status(refresh=True)


# ── 1. line endings ──────────────────────────────────────────────────────────

def test_crlf_server_lines_parse_into_clean_rows(monkeypatch):
    """mcp.py:97 splitlines and mcp.py:100 strip: CRLF output from a Windows
    console yields rows with no trailing CR in the status."""
    out = (HEADER.replace('\n', '\r\n')
           + 'alpha: https://a.example.com/mcp (HTTP) - ✔ Connected\r\n'
           + 'beta: npx beta-server - ✘ Failed to connect\r\n')
    assert _rows(monkeypatch, out) == [('alpha', 'ok'), ('beta', 'fail')]


# ── 2. BOM ───────────────────────────────────────────────────────────────────

@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/mcp.py:105 strip() does not remove '
                          'U+FEFF (not whitespace), so a BOM on the first server line '
                          'stays in the name')
def test_bom_on_a_server_line_is_not_kept_in_the_name(monkeypatch):
    """mcp.py:105 strips whitespace only; '\\ufeff'.isspace() is False, so a BOM
    written by a tool in front of the first row leaks into the displayed name."""
    out = '﻿github: npx github-server - ✔ Connected\n'
    assert _rows(monkeypatch, out) == [('github', 'ok')]


# ── 3-4. shapes of a server line ─────────────────────────────────────────────

def test_a_line_without_a_colon_is_dropped_not_listed(monkeypatch):
    """mcp.py:103-104: a line with no ':' is skipped, so a plain warning never
    becomes a server row."""
    out = HEADER + 'no server is configured here\n'
    assert _rows(monkeypatch, out) == []


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/mcp.py:103-105 only checks that a '
                          'colon is present, so a line that starts with ":" yields a '
                          'row with an empty name')
def test_a_line_starting_with_a_colon_is_not_an_empty_name_row(monkeypatch):
    """mcp.py:103-105: split(':')[0] of ': ✔ Connected' is '', and the row is kept
    with that empty name, which the menu then draws as a blank entry."""
    out = HEADER + ': https://x.example.com/mcp (HTTP) - ✔ Connected\n'
    names = [name for name, _ in _rows(monkeypatch, out)]
    assert '' not in names


# ── 5. duplicate names ───────────────────────────────────────────────────────

def test_duplicate_names_are_both_kept_in_cli_order(monkeypatch):
    """mcp.py:97-112 keeps every line. The CLI is the one that orders scopes, so
    a name listed twice (e.g. user and project) reaches the menu twice, in the
    order the CLI printed it. No precedence is applied in this module."""
    out = (HEADER
           + 'github: npx user-github - ✔ Connected\n'
           + 'github: https://g.example.com/mcp (HTTP) - ✘ Failed to connect\n')
    assert _rows(monkeypatch, out) == [('github', 'ok'), ('github', 'fail')]


# ── 6. secrets in URL userinfo, headers and failure text ─────────────────────

def test_secrets_in_url_userinfo_and_failure_text_never_reach_the_rows(monkeypatch):
    """mcp.py:105-112: only the name and a three-word status leave the parser,
    and the status is the text after the last ' - ', so URL userinfo and a token
    printed in a failure message are never stored or drawn. The status line only
    draws names."""
    out = (HEADER
           + 'svc: https://deploy:s3cret-pw@h.example.com/mcp (HTTP) - ✔ Connected\n'
           + 'api: https://a.example.com/mcp (HTTP) - ✘ Failed: Authorization: Bearer tok-9f2 - retry\n')
    rows = _rows(monkeypatch, out)
    assert rows == [('svc', 'ok'), ('api', 'fail')]
    monkeypatch.setattr(mcp_mod, 'mcp_servers', rows)
    shown = repr(rows) + mcp_mod.mcp_status_line()
    assert 's3cret-pw' not in shown
    assert 'tok-9f2' not in shown


# ── 7. detail pager shows the raw `mcp get` output ───────────────────────────

def test_detail_pager_shows_mcp_get_output_verbatim(monkeypatch):
    """mcp.py:386-392: _mcp_detail hands the `claude mcp get` text to the pager
    line by line with no masking, so an env value printed by the CLI is on
    screen. Pinned as the current behaviour; whether env values should be masked
    is an owner decision (see the report)."""
    get_out = ('svc:\n  Scope: User config\n  Command: npx svc\n'
               '  Environment:\n    API_KEY=sekret-123\n')
    shown = []
    monkeypatch.setattr(mcp_mod, 'run_with_progress',
                        lambda *a, **k: (get_out, False))
    monkeypatch.setattr(mcp_mod, 'pager',
                        lambda crumbs, lines, **k: shown.append(list(lines)) or None)
    mcp_mod._mcp_detail('svc')
    assert shown and any('API_KEY=sekret-123' in line for line in shown[0])


# ── 8. control characters in a server name ───────────────────────────────────

@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/mcp.py:105 keeps ESC and other control '
                          'characters in the name, and the name is drawn in the menu '
                          'and printed by global_claude_md_menu (mcp.py:226-245)')
def test_an_escape_sequence_in_a_server_name_is_not_kept(monkeypatch):
    """mcp.py:105: the name is only stripped of whitespace, so an ESC sequence in
    the first field reaches the menu rows and the 'Written to ...' print, where
    the terminal would interpret it."""
    rows = _rows(monkeypatch, HEADER + 'svc\x1b[2J: https://x.example.com/mcp (HTTP) - ✔ Connected\n')
    assert all('\x1b' not in name for name, _ in rows)


# ── 9. model reply that contains its own END marker ──────────────────────────

@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/mcp.py:173-205 writes tools_doc, which '
                          'is model output, without checking it for this server\'s END '
                          'marker; the file is then not well formed and every later '
                          'update of the block is refused')
def test_a_doc_with_its_own_end_marker_does_not_stick_the_block(tmp_path, monkeypatch):
    """mcp.py:173-205: the first write goes in (the marker is just text), but the
    file now holds three markers, an odd count, so well_formed (mcp.py:195) refuses
    every later rewrite of svc. The second update must succeed."""
    path = str(tmp_path / 'CLAUDE.md')
    monkeypatch.setattr(_c, 'global_claude_md_for', lambda cfgdir=None: path)
    doc = '| tool |\n<!-- MCP:svc:END -->\n| after |'
    assert mcp_mod.update_global_claude_md_mcp('svc', doc) is True
    assert mcp_mod.update_global_claude_md_mcp('svc', 'fresh doc') is True


# ── 10-11. config roots and the spawn environment ────────────────────────────

def test_tilde_and_env_var_cfgdirs_share_one_status_entry(tmp_path, monkeypatch):
    """mcp.py:65-70 keys the cache on resolve_config_dir (config.py:958-970), which
    expands '~' and $VAR. The same account spelled three ways is one probe, not
    three."""
    home = str(tmp_path / 'home')
    monkeypatch.setenv('ARCHEUS_MCP_ROOT', home)
    calls = _fake_cli(monkeypatch, HEADER + 'svc: npx s - ✔ Connected\n')
    real = os.path.join(home, 'acct')
    mcp_mod.get_mcp_status(os.path.join('~', 'acct'))
    mcp_mod.get_mcp_status(real)
    mcp_mod.get_mcp_status(os.path.join('$ARCHEUS_MCP_ROOT', 'acct'))
    assert len(calls) == 1


def test_spawn_env_carries_the_expanded_account_home(tmp_path, monkeypatch):
    """mcp.py:65-70 passes the raw cfgdir to account_env, which resolves it
    (config.py:949-955). The CLI must receive the absolute home, never '~/acct'."""
    calls = _fake_cli(monkeypatch, HEADER + 'svc: npx s - ✔ Connected\n')
    mcp_mod.get_mcp_status(os.path.join('~', 'acct'))
    env = calls[0][1]['env']
    assert env['CLAUDE_CONFIG_DIR'] == os.path.join(str(tmp_path / 'home'), 'acct')


# ── 12-13. unreadable CLAUDE.md followed by a write ──────────────────────────

def _unreadable(monkeypatch, path):
    real_open = builtins.open

    def guarded(file, *a, **k):
        if os.path.abspath(str(file)) == os.path.abspath(path):
            raise PermissionError(13, 'Permission denied', path)
        return real_open(file, *a, **k)

    monkeypatch.setattr(builtins, 'open', guarded)


def test_edit_menu_on_an_unreadable_claude_md_opens_it_and_writes_nothing(tmp_path, monkeypatch):
    """mcp.py:226-229: the edit entry checks only os.path.exists, so an existing
    but unreadable file is handed to the editor untouched and nothing is written
    (no stub, no atomic write)."""
    path = str(tmp_path / 'CLAUDE.md')
    with open(path, 'w', encoding='utf-8') as f:
        f.write('my notes\n')
    monkeypatch.setattr(_c, 'global_claude_md_for', lambda cfgdir=None: path)
    _unreadable(monkeypatch, path)
    writes, opened = [], []
    monkeypatch.setattr(_c, 'write_atomic', lambda *a, **k: writes.append(a) or True)
    monkeypatch.setattr(mcp_mod, 'open_in_editor', lambda p: opened.append(p))
    picks = iter(['__edit__'])
    monkeypatch.setattr(mcp_mod, 'menu', lambda items, title, **k: next(picks, None))
    mcp_mod.global_claude_md_menu()
    assert writes == []
    assert opened == [path]


def test_analyse_then_write_on_an_unreadable_claude_md_writes_nothing(tmp_path, monkeypatch):
    """mcp.py:189-193 and mcp.py:226-245: the model is called, the update refuses
    the unreadable file, nothing is written, and the menu says so instead of
    claiming success."""
    path = str(tmp_path / 'CLAUDE.md')
    with open(path, 'w', encoding='utf-8') as f:
        f.write('my notes\n')
    monkeypatch.setattr(_c, 'global_claude_md_for', lambda cfgdir=None: path)
    _unreadable(monkeypatch, path)
    writes, printed = [], []
    monkeypatch.setattr(_c, 'write_atomic', lambda *a, **k: writes.append(a) or True)
    monkeypatch.setattr(memory, '_claude_stdin', lambda *a, **k: '| tool |')
    monkeypatch.setattr(mcp_mod, 'mcp_servers', [('svc', 'ok')])
    monkeypatch.setattr(mcp_mod, '_cls', lambda: None)
    monkeypatch.setattr(mcp_mod, 'pause', lambda *a, **k: None)
    monkeypatch.setattr(mcp_mod, 'menu', lambda items, title, **k:
                        'mcp:svc' if not printed else None)
    monkeypatch.setattr('builtins.print', lambda *a, **k: printed.append(' '.join(map(str, a))))
    mcp_mod.global_claude_md_menu()
    assert writes == []
    assert any('Failed to write' in line for line in printed)
