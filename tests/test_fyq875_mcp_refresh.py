import pytest

from claude_sessions import ctxaudit, hooks, mcp, workspace


def test_fyq875_a_refresh_that_answers_clears_a_failed_boot_check(tmp_path, monkeypatch):
    monkeypatch.setattr(workspace, '_global_md_paths', lambda: [])
    monkeypatch.setattr(hooks, '_load', lambda cfgdir=None: {})
    monkeypatch.setattr(ctxaudit, 'tokens_estimate', lambda s: len(s))
    monkeypatch.setattr(mcp, '_mcp_ready', True)
    monkeypatch.setattr(mcp, '_mcp_error', True)
    monkeypatch.setattr(mcp, 'mcp_servers', [])
    monkeypatch.setattr(mcp, 'get_claude_exe', lambda: 'claude')
    monkeypatch.setattr(mcp, '_list_servers', lambda: [])
    monkeypatch.setattr(mcp, 'get_mcp_status', lambda refresh=False: ['srv'])
    monkeypatch.setattr(mcp, 'flash', lambda *a, **k: None)
    picks = iter(['__refresh__', None])
    monkeypatch.setattr(mcp, 'menu', lambda items, title: next(picks))
    mcp.mcp_manager_menu()
    row = next(i for i in ctxaudit.audit_items(str(tmp_path), None, {})
               if i['label'].startswith('MCP'))
    assert row['tokens'] == ctxaudit.MCP_TOKENS_PER_SERVER


@pytest.mark.xfail(strict=True, reason='OWNER: a failed boot check with no servers still shows '
                   'the "status unknown" row (pinned by test_mcp_row_stays_when_the_check_failed); '
                   'owner decides whether an unanswered check with no servers stays silent')
def test_fyq875_owner_a_failed_check_with_no_servers_stays_silent(tmp_path, monkeypatch):
    monkeypatch.setattr(workspace, '_global_md_paths', lambda: [])
    monkeypatch.setattr(hooks, '_load', lambda cfgdir=None: {})
    monkeypatch.setattr(ctxaudit, 'tokens_estimate', lambda s: len(s))
    monkeypatch.setattr(mcp, '_mcp_ready', True)
    monkeypatch.setattr(mcp, '_mcp_error', True)
    monkeypatch.setattr(mcp, 'mcp_servers', [])
    assert not [i for i in ctxaudit.audit_items(str(tmp_path), None, {})
                if i['label'].startswith('MCP')]
