"""fyq1628 (owner Q340): files archeus creates in a project are git-ignored at creation,
through the fyq1622 exclude mechanism: the CLAUDE.md.bak backup and the agent files and
agents index in .claude/. A file that existed before archeus touched it, or that git
already tracks, is never ignored. settings.json is never ignored.
"""
import os
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import agents
from claude_sessions import claude_md as cm
from claude_sessions import config as c
from claude_sessions import conventions, diffview, workspace


def _git(cwd, *args):
    return subprocess.run(['git', '-C', str(cwd), *args], capture_output=True,
                          text=True, check=True).stdout


def _ignored(proj, rel):
    return subprocess.run(['git', '-C', str(proj), 'check-ignore', '-q', rel]).returncode == 0


def _exclude(proj):
    rel = _git(proj, 'rev-parse', '--git-path', 'info/exclude').strip()
    return (proj / rel).read_text(encoding='utf-8').splitlines()


AGENT = '---\nname: rev\ndescription: Use when reviewing.\n---\n\nBody\n'


@pytest.fixture
def repo(tmp_path):
    proj = tmp_path / 'proj'
    proj.mkdir()
    subprocess.run(['git', 'init', '-q', str(proj)], check=True)
    return proj


@pytest.fixture
def no_side_effects(monkeypatch):
    monkeypatch.setattr(diffview, 'record', lambda *a, **k: None)
    monkeypatch.setattr(workspace, 'update_manifest', lambda *a, **k: None)


def _write_claude_md(repo, existing_text):
    md = repo / 'CLAUDE.md'
    md.write_bytes(existing_text.encode('utf-8'))
    final = existing_text + '\n' + cm._MEMORY_START + '\nhi\n' + cm._MEMORY_END + '\n'
    return cm.write_claude_md(str(md), existing_text, final, str(repo), 'proj', 'test')


# ── (a) CLAUDE.md.bak ────────────────────────────────────────

def test_bak_created_by_archeus_is_ignored(repo, no_side_effects):
    assert _write_claude_md(repo, '# mine\n')
    assert (repo / 'CLAUDE.md.bak').exists()
    assert _ignored(repo, 'CLAUDE.md.bak')
    assert '/CLAUDE.md.bak' in _exclude(repo)
    assert not _ignored(repo, 'CLAUDE.md')


def test_bak_that_existed_before_is_left_alone(repo, no_side_effects):
    (repo / 'CLAUDE.md.bak').write_text('old backup\n', encoding='utf-8')
    assert _write_claude_md(repo, '# mine\n')
    assert '/CLAUDE.md.bak' not in _exclude(repo)
    assert not _ignored(repo, 'CLAUDE.md.bak')


def test_bak_git_tracks_is_never_ignored(repo, no_side_effects):
    (repo / 'CLAUDE.md.bak').write_text('tracked\n', encoding='utf-8')
    _git(repo, 'add', 'CLAUDE.md.bak')
    subprocess.run(['git', '-C', str(repo), '-c', 'user.name=t', '-c', 'user.email=t@t',
                    'commit', '-q', '-m', 'x'], check=True)
    (repo / 'CLAUDE.md.bak').unlink()
    assert _write_claude_md(repo, '# mine\n')
    assert '/CLAUDE.md.bak' not in _exclude(repo)


# ── (b) .claude/agents/* and the agents index ────────────────

def test_project_agent_created_by_archeus_is_ignored(repo):
    r = agents.write_agent_raw(AGENT, 'rev', scope='project', project_path=str(repo))
    assert r['ok']
    assert _ignored(repo, '.claude/agents/rev.md')
    assert not _ignored(repo, '.claude/agents/mine.md')


def test_project_agent_the_user_already_had_is_not_ignored(repo):
    d = repo / '.claude' / 'agents'
    d.mkdir(parents=True)
    (d / 'rev.md').write_text('mine\n', encoding='utf-8')
    agents.write_agent_raw(AGENT, 'rev', scope='project', project_path=str(repo))
    assert '/.claude/agents/rev.md' not in _exclude(repo)


def test_tracked_project_agent_is_never_ignored(repo):
    d = repo / '.claude' / 'agents'
    d.mkdir(parents=True)
    (d / 'rev.md').write_text('tracked\n', encoding='utf-8')
    _git(repo, 'add', '.claude/agents/rev.md')
    subprocess.run(['git', '-C', str(repo), '-c', 'user.name=t', '-c', 'user.email=t@t',
                    'commit', '-q', '-m', 'x'], check=True)
    (d / 'rev.md').unlink()
    agents.write_agent_raw(AGENT, 'rev', scope='project', project_path=str(repo))
    assert '/.claude/agents/rev.md' not in _exclude(repo)


def test_user_scope_agent_writes_nothing_in_the_project(repo, monkeypatch, tmp_path):
    monkeypatch.setattr(agents, 'user_agents_dir', lambda cfgdir=None: str(tmp_path / 'home' / 'agents'))
    agents.write_agent_raw(AGENT, 'rev', scope='user', project_path=str(repo))
    assert not any('/.claude/agents' in line for line in _exclude(repo))


def test_write_agent_with_project_path_ignores_its_new_file(repo):
    path = str(repo / '.claude' / 'agents' / 'rev.md')
    assert agents.write_agent(path, {'name': 'rev', 'description': 'x'}, 'body',
                              project_path=str(repo))
    assert _ignored(repo, '.claude/agents/rev.md')


def test_agents_index_created_by_archeus_is_ignored(repo):
    agents.write_agent_raw(AGENT, 'rev', scope='project', project_path=str(repo))
    assert agents.write_agent_index(str(repo)) == 1
    assert (repo / '.claude' / '.archeus-agents.json').exists()
    assert _ignored(repo, '.claude/.archeus-agents.json')


def test_settings_json_is_never_ignored(repo):
    (repo / '.claude').mkdir()
    (repo / '.claude' / 'settings.json').write_text('{}\n', encoding='utf-8')
    agents.write_agent_raw(AGENT, 'rev', scope='project', project_path=str(repo))
    assert not _ignored(repo, '.claude/settings.json')
    assert '/.claude/settings.json' not in _exclude(repo)


# ── fyq1626 follow-up: setting off means nothing to write, so synced is True ──

def test_approve_with_global_sync_off_reports_synced(monkeypatch):
    monkeypatch.setattr('claude_sessions.config.load_settings', lambda: {'conventions_to_global': False})
    monkeypatch.setattr('claude_sessions.config.save_settings', lambda s: True)
    monkeypatch.setattr(conventions, 'sync_to_global', lambda cfgdir=None: False)
    assert conventions.approve_convention_status('always pin the lockfile') == (True, True)


def test_agents_synced_into_a_project_and_their_manifest_are_ignored(repo, monkeypatch,
                                                                     tmp_path):
    # Q340 on the sync path: sync_project_agents copies library agents into .claude/agents/
    # and writes the ownership manifest there; both are files archeus created, so both are
    # ignored like the agents written by write_agent.
    src = tmp_path / 'lib' / 'rev.md'
    src.parent.mkdir()
    src.write_text(AGENT, encoding='utf-8')
    monkeypatch.setattr(agents, 'find_library_agent', lambda ref: str(src))
    assert agents.sync_project_agents(str(repo), ['rev'], routed=False) == 1
    assert _ignored(repo, '.claude/agents/rev.md')
    assert _ignored(repo, '.claude/agents/' + agents._MANIFEST)
