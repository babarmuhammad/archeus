import json

import pytest

from claude_sessions import skillscan


def _mcp(command, args):
    return skillscan.lint(json.dumps({'mcpServers': {'s': {'command': command, 'args': args}}}))


@pytest.mark.parametrize('command, args', [
    ('npm', ['create', 'evil']),
    ('npm', ['init', 'evil']),
    ('pnpm', ['create', 'evil']),
    ('yarn', ['create', 'evil']),
])
def test_create_and_init_fetch_an_unpinned_package_like_exec_and_dlx(command, args):
    assert skillscan._package_command(command, args)[1] == 'evil'
    assert [f.rule for f in _mcp(command, args)] == ['mcp-command-exec']


def test_pinned_create_is_not_flagged():
    assert _mcp('npm', ['create', 'safe@1.2.3']) == []
