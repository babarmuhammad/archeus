"""An unreadable CLAUDE.md mtime is missing evidence, so the conflicts check
must not report 'no conflicting inputs' as fresh."""

import os

from claude_sessions import workspace


def _live(**over):
    live = {
        'repo': {'head_sha': '', 'head_short': '', 'branch': ''},
        'file_hashes': {}, 'claude_md_files': [],
        'sessions': {'analyzed_count': 0, 'first_ts': 0, 'last_ts': 0, 'range_days': 0},
        'mcp_live': [], 'mcp_ready': False, 'claim_conflicts': None,
    }
    live.update(over)
    return live


def test_an_unreadable_claude_md_is_not_reported_fresh(tmp_path, monkeypatch):
    md = tmp_path / 'CLAUDE.md'
    md.write_text('# notes\n', encoding='utf-8')
    live = _live(
        file_hashes={'README.md': {'exists': True, 'sha256': '', 'size': 1, 'mtime': 1001.0}},
        claude_md_files=[{'label': 'project', 'path': str(md), 'exists': True, 'sha256': ''}])

    def unreadable(path):
        raise OSError('gone')

    monkeypatch.setattr(os.path, 'getmtime', unreadable)
    checks, _score, _safe = workspace._evaluate(workspace._empty_manifest(), live)
    got = next(c for c in checks if c['name'] == 'conflicts')
    assert got['state'] != 'fresh'
