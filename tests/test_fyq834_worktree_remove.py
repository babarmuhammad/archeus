import subprocess

import pytest

from claude_sessions import worktrees


def test_remove_accepts_a_symlinked_path_the_board_joins_to_a_listed_worktree(tmp_path, monkeypatch):
    real = tmp_path / 'real'
    real.mkdir()
    main = tmp_path / 'main'
    main.mkdir()
    alias = tmp_path / 'alias'
    try:
        made = subprocess.run(['cmd', '/c', 'mklink', '/J', str(alias), str(real)],
                              capture_output=True)
    except OSError:                                   # no cmd.exe: POSIX, the junction test is Windows-only
        pytest.skip('cannot create a directory link here')
    if made.returncode != 0:
        pytest.skip('cannot create a directory link here')
    monkeypatch.setattr(worktrees, 'dirty', lambda p: (0, ''))
    monkeypatch.setattr(worktrees, 'list_worktrees', lambda p: [
        {'path': str(main), 'main': True}, {'path': str(real), 'main': False}])
    monkeypatch.setattr(worktrees, '_git', lambda args, cwd, timeout=30: 'removed')
    ok, _ = worktrees.remove(str(alias))
    assert ok
