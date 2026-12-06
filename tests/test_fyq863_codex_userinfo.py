from claude_sessions import codex


def test_codex_origin_drops_query_and_fragment_credentials():
    out = codex._no_userinfo('https://x.example/mcp?token=ghp_SECRET#frag_SECRET')
    assert 'SECRET' not in out
    assert '?' not in out and '#' not in out
