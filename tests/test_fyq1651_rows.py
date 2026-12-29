"""fyq1651 (Qwen triage T-2797 F11, T-2802 F9/F10, T-2805 F4/F5/F9, T-2809 F7/F9): the
git exclude helpers fail closed when git cannot answer, skip the project root and
folders, read pathspecs literally, run git with the project's hooks and fsmonitor off,
refuse names that would split an exclude line, and drop empty entries. The agent copy
loop writes one exclude batch. The approve route accepts only a known repo. A nested
value under a secret key is redacted with the key.
"""
import os
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from harness import Sandbox  # noqa: E402

from archeus.core.redact import redact_json  # noqa: E402
from claude_sessions import agents  # noqa: E402
from claude_sessions import config as c  # noqa: E402
from claude_sessions import gui_api  # noqa: E402


def _git(cwd, *args):
    subprocess.run(['git', '-C', str(cwd), '-c', 'user.name=t', '-c', 'user.email=t@t',
                    *args], capture_output=True, check=True)


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / 'repo'
    r.mkdir()
    subprocess.run(['git', 'init', '-q', str(r)], check=True)
    return r


def _exclude(repo):
    p = repo / '.git' / 'info' / 'exclude'
    return p.read_text(encoding='utf-8') if p.exists() else ''


def _lines(repo):
    return _exclude(repo).splitlines()


# ── T-2802 F9: git cannot answer ls-files: no exclude line ──────────────────

def test_exclude_created_skips_when_git_cannot_answer_ls_files(repo, monkeypatch):
    real = c._proc.run

    def unanswered(args, **kw):
        if 'ls-files' in args:
            return None
        return real(args, **kw)

    monkeypatch.setattr(c._proc, 'run', unanswered)
    (repo / 'new.md').write_text('x', encoding='utf-8')
    c.exclude_created(str(repo), str(repo / 'new.md'), False)
    assert '/new.md' not in _lines(repo)


# ── T-2802 F10: the project root and folders are never excluded ─────────────

def test_exclude_created_ignores_project_root_and_folders(repo):
    (repo / 'sub').mkdir()
    c.exclude_created(str(repo), str(repo), False)
    c.exclude_created(str(repo), str(repo / 'sub'), False)
    assert not [l for l in _lines(repo) if l.startswith('/') and l.rstrip('/') in ('/.', '/sub')]


# ── T-2802 F10: a pathspec glob in a file name matches nothing else ─────────
# a[1].md as a pathspec glob matches the tracked a1.md; read literally it does not

def test_exclude_created_reads_file_name_as_literal_pathspec(repo):
    (repo / 'a1.md').write_text('x', encoding='utf-8')
    _git(repo, 'add', 'a1.md')
    _git(repo, 'commit', '-q', '-m', 'base')
    (repo / 'a[1].md').write_text('y', encoding='utf-8')
    c.exclude_created(str(repo), str(repo / 'a[1].md'), False)
    assert '/a\\[1\\].md' in _lines(repo)


# ── T-2805 F4: git runs with the project's hooks and fsmonitor switched off ─

def test_git_tracks_runs_git_hardened(repo, monkeypatch):
    seen = []
    real = c._proc.run

    def spy(args, **kw):
        seen.append(list(args))
        return real(args, **kw)

    monkeypatch.setattr(c._proc, 'run', spy)
    c.git_tracks(str(repo), 'x.md')
    argv = [a for a in seen if 'ls-files' in a][0]
    assert 'core.fsmonitor=false' in argv
    assert '--no-optional-locks' in argv


# ── T-2809 F7: a newline in a name cannot split one exclude line in two ─────

def test_exclude_from_git_refuses_a_name_with_a_newline(repo):
    assert c.exclude_from_git(str(repo), ['a\nb.md']) is False
    assert 'b.md' not in _lines(repo)


# ── T-2809 F9: an empty entry is not a root ignore ──────────────────────────

def test_exclude_from_git_drops_an_empty_wild_name(repo):
    assert c.exclude_from_git(str(repo), [''], wild_name=True) is False
    assert '/' not in _lines(repo)


# ── T-2805 F9: the agent copy loop writes one exclude batch ─────────────────

def test_agent_sync_excludes_new_files_in_one_call(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    names = ['a', 'b', 'c']
    for n in names:
        d = sb.agents_lib / '01-core'
        d.mkdir(parents=True, exist_ok=True)
        agents.write_agent(str(d / ('%s.md' % n)), {'name': n, 'description': 'Use when x.'}, 'Body.')
    proj = tmp_path / 'proj'
    proj.mkdir()
    calls = []
    real = c.exclude_from_git

    def spy(project_path, rel_paths, wild_name=False):
        calls.append(list(rel_paths))
        return real(project_path, rel_paths, wild_name)

    monkeypatch.setattr(c, 'exclude_from_git', spy)
    assert agents.sync_project_agents(str(proj), ['01-core/%s' % n for n in names]) == 3
    agent_calls = [r for r in calls if any(p.endswith('.md') and 'agents/' in p and
                                           os.path.basename(p) != agents._MANIFEST for p in r)]
    assert len(agent_calls) == 1


# ── T-2805 F5: approve_repo accepts only a known repo ───────────────────────

def test_approve_route_rejects_an_unknown_path(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    stray = tmp_path / 'stray'
    stray.mkdir()
    subprocess.run(['git', 'init', '-q', str(stray)], check=True)
    with pytest.raises(gui_api.BadRequest):
        gui_api.POST_ROUTES['/api/memory/approve_repo'](None, {'path': str(stray)})
    assert c.load_settings().get('repo_graphs_approved') in (None, [])


# ── T-2797 F11: a nested value under a secret key is redacted ───────────────

SECRET = 'wJalrXUtnFEMI/K7MDENG'


def test_nested_value_under_secret_key_is_redacted():
    out = redact_json({'aws_secret_access_key': {'value': SECRET}})
    assert SECRET not in repr(out)


def test_nested_list_under_secret_key_is_redacted():
    out = redact_json({'aws_secret_access_key': {'value': [SECRET]}})
    assert SECRET not in repr(out)


def test_plain_nested_config_is_left_alone():
    assert redact_json({'config': {'name': 'archeus'}}) == {'config': {'name': 'archeus'}}
