import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pytest

from harness import Sandbox
from claude_sessions import agents


def _seed(sb, body):
    d = sb.agents_lib / '01-core'
    d.mkdir(parents=True, exist_ok=True)
    agents.write_agent(str(d / 'a.md'), {'name': 'a', 'description': 'Use when x.'}, body)


def test_failed_managed_overwrite_keeps_the_prior_agent_file(monkeypatch, tmp_path):
    """A managed agent file is rewritten in place; a write that fails after the
    file is opened must leave the previous content, not a truncated file."""
    sb = Sandbox(monkeypatch, tmp_path)
    _seed(sb, 'Body v1.')
    proj = tmp_path / 'proj'
    proj.mkdir()
    assert agents.sync_project_agents(str(proj), ['01-core/a']) == 1
    target = proj / '.claude' / 'agents' / 'a.md'
    before = target.read_bytes()

    _seed(sb, 'Body v2.')
    real_stamp = agents._stamp
    # a lone surrogate cannot be encoded: the write fails after the file was opened
    monkeypatch.setattr(agents, '_stamp', lambda text, fn: real_stamp(text, fn) + '\ud800')
    agents.sync_project_agents(str(proj), ['01-core/a'])

    assert target.read_bytes() == before


def test_agents_dir_reached_through_a_link_is_not_written(monkeypatch, tmp_path):
    """A project whose .claude/agents is a link to another folder must not get
    agent files (or the manifest) in that folder."""
    sb = Sandbox(monkeypatch, tmp_path)
    _seed(sb, 'Body.')
    proj = tmp_path / 'proj'
    (proj / '.claude').mkdir(parents=True)
    outside = tmp_path / 'outside'
    outside.mkdir()
    link = str(proj / '.claude' / 'agents')
    try:
        os.symlink(str(outside), link, target_is_directory=True)
    except OSError:
        # no symlink privilege on Windows: a junction is the same link for this check
        if subprocess.run(['cmd', '/c', 'mklink', '/J', link, str(outside)],
                          capture_output=True).returncode:
            pytest.skip('no symlink or junction on this host')

    agents.sync_project_agents(str(proj), ['01-core/a'])

    assert sorted(os.listdir(outside)) == []
