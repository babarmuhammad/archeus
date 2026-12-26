from claude_sessions import workspace


def _live(mcp):
    return {
        'repo': {'head_sha': '', 'head_short': '', 'branch': ''},
        'file_hashes': {}, 'claude_md_files': [],
        'sessions': {'analyzed_count': 0, 'first_ts': 0, 'last_ts': 0, 'range_days': 0},
        'mcp_live': mcp, 'mcp_ready': True, 'claim_conflicts': None,
    }


def test_undocumented_mcp_name_is_cleaned_before_it_is_shown():
    name = 'evil\x1b]0;owned\x07srv'
    checks, _score, _safe = workspace._evaluate(
        workspace._empty_manifest(), _live([{'name': name, 'documented': False}]))
    detail = next(c['detail'] for c in checks if c['name'] == 'mcp_docs')
    assert '\x1b' not in detail and '\x07' not in detail
    assert 'undocumented: ' in detail
