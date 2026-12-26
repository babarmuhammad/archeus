import random
import string
import time
from pathlib import Path

from archeus.core.redact import redact
from claude_sessions import ctxaudit, health, mcp, workspace

APP_JS = Path(__file__).resolve().parent.parent / 'claude_sessions' / 'web' / 'app.js'
LETTERS = string.ascii_letters


def _cut(tok, k, rnd):
    cuts = sorted(rnd.sample(range(3, len(tok) - 3), k - 1))
    pieces, prev = [], 0
    for c in cuts:
        pieces.append(tok[prev:c])
        prev = c
    pieces.append(tok[prev:])
    return pieces


def test_a_letters_token_cut_into_ten_or_twelve_lines_is_masked_whole():
    rnd = random.Random(7)
    leaks = []
    for k in (10, 12):
        for _ in range(200):
            tok = ''.join(rnd.choice(LETTERS) for _ in range(48))
            pieces = _cut(tok, k, rnd)
            out = redact('token=' + '\n'.join(pieces) + '\nend of log\n')
            if any(p in out for p in pieces if len(p) >= 12):
                leaks.append((k, tok))
    assert leaks == []


def _fresh_mcp(monkeypatch):
    monkeypatch.setattr(mcp, '_mcp_started', False)
    monkeypatch.setattr(mcp, '_mcp_ready', False)
    monkeypatch.setattr(mcp, '_mcp_error', False)
    monkeypatch.setattr(mcp, 'mcp_servers', [])
    monkeypatch.setattr(mcp, 'get_mcp_status', lambda cfgdir=None, refresh=False: [('srv', 'ok')])


def _wait_for_cache():
    deadline = time.time() + 5
    while not mcp._mcp_ready and time.time() < deadline:
        time.sleep(0.01)
    assert mcp._mcp_ready
    assert mcp.mcp_servers == [('srv', 'ok')]


def test_the_ctxaudit_reader_starts_the_mcp_probe(tmp_path, monkeypatch):
    _fresh_mcp(monkeypatch)
    monkeypatch.setattr(workspace, '_global_md_paths', lambda: [])
    ctxaudit.audit_items(str(tmp_path), None, {})
    assert mcp._mcp_started
    _wait_for_cache()


def test_the_workspace_reader_starts_the_mcp_probe(tmp_path, monkeypatch):
    _fresh_mcp(monkeypatch)
    monkeypatch.setattr(workspace, '_global_md_paths', lambda: [])
    workspace._gather_live(str(tmp_path), None)
    assert mcp._mcp_started
    _wait_for_cache()


def test_the_health_reader_starts_the_mcp_probe(monkeypatch):
    _fresh_mcp(monkeypatch)
    health._check_mcp()
    assert mcp._mcp_started
    _wait_for_cache()


def test_the_mcp_detail_match_trims_the_server_name_too():
    src = APP_JS.read_text(encoding='utf-8')
    assert "firstChild.textContent.trim()===x.name.trim()" in src
