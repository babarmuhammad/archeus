"""fyq773: the status screen's MCP servers count says 'not read yet' before MCP discovery ends."""

import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import workspace  # noqa: E402

ANSI = re.compile(r'\x1b\[[0-9;]*m')


def _status(monkeypatch, tmp_path, mcp_ready):
    live = {'repo': {'head_short': 'abc1234', 'branch': 'main'},
            'sessions': {'analyzed_count': 3}, 'mcp_live': [], 'mcp_ready': mcp_ready}
    checks = [{'name': 'repo', 'state': 'fresh', 'applicable': True, 'detail': 'd'}]
    monkeypatch.setattr(workspace, 'compute_status',
                        lambda project_path, proj_folder=None: ({'schema': 1}, live, checks, 90, True))
    lines, *_ = workspace._status_lines(str(tmp_path), None)
    return next(ANSI.sub('', ln) for ln in lines if 'MCP servers' in ANSI.sub('', ln))


def test_mcp_count_says_not_read_yet_before_discovery_ends(monkeypatch, tmp_path):
    assert 'not read yet' in _status(monkeypatch, tmp_path, mcp_ready=False)


def test_mcp_count_is_zero_once_discovery_ends(monkeypatch, tmp_path):
    line = _status(monkeypatch, tmp_path, mcp_ready=True)
    assert 'not read yet' not in line and line.split('MCP servers', 1)[1].strip().startswith('0')
