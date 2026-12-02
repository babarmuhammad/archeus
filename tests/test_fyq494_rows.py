"""fyq494 rows: codex lazy archeus import, manifest save failure recorded,
unknown overlaps reported, worktree remove from outside the repo parent."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
GIT = ['git', '-c', 'user.email=t@example.invalid', '-c', 'user.name=t',
       '-c', 'commit.gpgsign=false']


@pytest.fixture
def isolated_home(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude-config'))
    return tmp_path


def _git(cwd, *args):
    subprocess.run(GIT + list(args), cwd=cwd, check=True, capture_output=True)


def _repo_with_worktree(tmp_path, wt_name):
    repo = tmp_path / 'repo'
    repo.mkdir()
    _git(repo, 'init', '-q')
    _git(repo, 'commit', '-q', '--allow-empty', '-m', 'init')
    wt = tmp_path / wt_name
    _git(repo, 'worktree', 'add', '-q', '-b', 'feat', str(wt))
    return repo, wt


def test_codex_module_has_no_top_level_archeus_import():
    import ast
    tree = ast.parse((REPO / 'claude_sessions' / 'codex.py').read_text(encoding='utf-8'))
    top = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))
           and 'archeus' in ast.unparse(n)]
    assert top == []


@pytest.mark.xfail(strict=True, reason='OWNER: claude_sessions/transcripts.py imports '
                   'archeus.core at module level, so codex still cannot load without it')
def test_codex_imports_with_archeus_package_blocked():
    code = "import sys; sys.modules['archeus'] = None; import claude_sessions.codex"
    r = subprocess.run([sys.executable, '-c', code], cwd=REPO,
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-800:]


def test_failed_manifest_write_is_recorded_as_an_event(isolated_home, monkeypatch):
    from claude_sessions import config, events, workspace
    project = isolated_home / 'proj'
    project.mkdir()
    monkeypatch.setattr(config, 'write_json_atomic', lambda *a, **k: False)
    recorded = []
    monkeypatch.setattr(events, 'record', lambda *a, **k: recorded.append((a, k)))
    assert workspace.update_manifest(str(project), None, 'scaffold') is None
    assert recorded, 'a manifest that was not saved must leave an event'


def test_board_names_worktrees_whose_overlap_is_unknown(isolated_home, monkeypatch):
    from claude_sessions import worktrees
    repo, wt = _repo_with_worktree(isolated_home, 'wt-unknown')
    real_dirty = worktrees._dirty_files
    monkeypatch.setattr(worktrees, '_dirty_files',
                        lambda p: None if os.path.normcase(p) == os.path.normcase(str(wt))
                        else real_dirty(p))
    out = worktrees.board(str(repo), None, by_cwd={})
    assert os.path.normcase(str(wt)) in {os.path.normcase(p)
                                         for p in out.get('overlaps_unknown', [])}


@pytest.mark.xfail(strict=True, reason='OWNER: worktree remove runs git from the parent '
                   'folder, pinned by test_gaps26/test_gaps6/test_gaps27 (exact cwd and argv); '
                   'a worktree beside its repo cannot be removed until the owner picks the cwd')
def test_remove_worktree_whose_parent_is_not_a_repo(isolated_home):
    from claude_sessions import worktrees
    _repo, wt = _repo_with_worktree(isolated_home, 'wt-outside')
    ok, msg = worktrees.remove(str(wt))
    assert ok, msg
    assert not wt.exists()
