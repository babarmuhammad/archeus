"""Qwen T-2579 F6 (second half): the CLAUDE.md freshness row must not say
"repo moved" while git gives no answer."""

from claude_sessions import workspace as w

SHA_A = 'a' * 40
HASH_A = 'h' * 64


def _manifest():
    m = w._empty_manifest()
    m['baseline'] = {'head_at_gen': SHA_A, 'readme_hash': HASH_A, 'sessions_at_gen': 3}
    return m


def _live(repo_ready=True, **over):
    live = {
        'repo': {'head_sha': SHA_A, 'head_short': SHA_A[:7], 'branch': 'main'},
        'file_hashes': {'README.md': {'exists': True, 'sha256': HASH_A}},
        'claude_md_files': [{'label': 'project', 'exists': True}],
        'sessions': {'analyzed_count': 3, 'first_ts': 0, 'last_ts': 0, 'range_days': 0},
        'mcp_live': [],
        'mcp_ready': True,
        'repo_ready': repo_ready,
        'claim_conflicts': None,
    }
    live.update(over)
    return live


def _row(checks, name='claude_md_fresh'):
    return next(c for c in checks if c['name'] == name)


def test_git_down_does_not_report_repo_moved():
    live = _live(repo={'head_sha': '', 'head_short': '', 'branch': ''}, repo_ready=False)
    checks, _score, _safe = w._evaluate(_manifest(), live)
    row = _row(checks)
    assert 'repo moved' not in row['detail']
    assert row['state'] == 'fresh'
    assert row['applicable'] is False
    assert 'not judged' in row['detail']


def test_git_down_still_reports_a_changed_readme():
    live = _live(repo={'head_sha': '', 'head_short': '', 'branch': ''}, repo_ready=False,
                 file_hashes={'README.md': {'exists': True, 'sha256': 'x' * 64}})
    checks, _score, _safe = w._evaluate(_manifest(), live)
    row = _row(checks)
    assert row['state'] == 'stale'
    assert row['detail'] == 'CLAUDE.md may be outdated (README changed)'


def test_git_answered_and_head_moved_still_says_repo_moved():
    live = _live(repo={'head_sha': 'b' * 40, 'head_short': 'bbbbbbb', 'branch': 'main'})
    checks, _score, _safe = w._evaluate(_manifest(), live)
    row = _row(checks)
    assert row['state'] == 'stale'
    assert row['detail'] == 'CLAUDE.md may be outdated (repo moved)'
    assert row['applicable'] is True


def test_git_answered_and_unchanged_is_fresh():
    checks, _score, _safe = w._evaluate(_manifest(), _live())
    row = _row(checks)
    assert row['state'] == 'fresh'
    assert row['applicable'] is True
