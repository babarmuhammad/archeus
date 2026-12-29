"""An unavailable repo must not be cached as clean (T-2442 F1)."""

from claude_sessions import connections, repos, worktrees


def test_unavailable_repo_is_listed_but_not_remembered(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude'))
    repo = str(tmp_path / 'repo')
    remembered = {}
    monkeypatch.setattr(connections, '_discover_repos', lambda root, proj_folder=None: [repo])
    monkeypatch.setattr(repos, 'classify', lambda path: 'repo')
    monkeypatch.setattr(repos, 'remember', lambda measured: remembered.update(measured))
    monkeypatch.setattr(worktrees, 'list_worktrees', lambda path: [])
    monkeypatch.setattr(worktrees, '_sessions_by_cwd', lambda *a, **k: {})

    board = worktrees.project_board(str(tmp_path))

    # the UI still shows the repo as unavailable ...
    assert [r['path'] for r in board['repos']] == [repo]
    assert board['repos'][0]['unavailable'] is True
    # ... but no fake "clean, no head" measurement goes into the shared cache
    assert repo not in remembered
